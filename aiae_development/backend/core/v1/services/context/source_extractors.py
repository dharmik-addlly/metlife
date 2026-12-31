"""Bounded in-memory extraction for supported Context evidence formats.

Extractors support controlled text, CSV, JSON, Office, spreadsheet and diagram formats.
Archive size, entry count and output limits protect memory while extracted content
remains labelled as untrusted evidence.
"""

import csv
import json
import re
import zipfile
from datetime import date, datetime, time
from html.parser import HTMLParser
from io import BytesIO, StringIO
from pathlib import PurePath

import xlrd
from defusedxml import ElementTree
from docx import Document
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.context.sample_profiles import SampleScan
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES

SUPPORTED_SOURCE_EXTENSIONS = frozenset(
    {
        ".csv",
        ".docx",
        ".htm",
        ".html",
        ".json",
        ".md",
        ".pdf",
        ".pptx",
        ".srt",
        ".txt",
        ".vsdx",
        ".vtt",
        ".xls",
        ".xlsx",
    }
)

UNTRUSTED_SOURCE_NOTICE = render_prompt(
    "context/source_extractors_messages", "untrusted_source_notice"
)

_ZIP_SOURCE_EXTENSIONS = frozenset({".docx", ".pptx", ".vsdx", ".xlsx"})
_MAX_ARCHIVE_MEMBERS = 10_000
_MAX_ARCHIVE_EXPANDED_BYTES = DEFAULT_MAX_ARTIFACT_SIZE_BYTES
_MAX_ARCHIVE_COMPRESSION_RATIO = 100
_MIN_SUSPICIOUS_MEMBER_BYTES = 1024 * 1024


class SourceExtractionError(ValueError):
    """A source cannot be safely prepared for the model request."""


class _BoundedTextBuilder:
    """Collect extracted text without exceeding a character limit."""

    def __init__(self, max_characters: int) -> None:
        """Create an empty builder with a maximum output length."""
        self._max_characters = max_characters
        self._length = 0
        self._parts: list[str] = []

    def append(self, value: str, *, separator: str = "\n") -> None:
        """Append non-empty text or reject output that exceeds the limit."""
        if not value:
            return
        prefix = separator if self._parts else ""
        next_length = self._length + len(prefix) + len(value)
        if next_length > self._max_characters:
            raise SourceExtractionError("The source content exceeds the allowed limit.")
        self._parts.extend((prefix, value))
        self._length = next_length

    def build(self) -> str:
        """Join and normalize the collected text."""
        return _normalize("".join(self._parts))


def extract_source(
    filename: str,
    data: bytes,
    *,
    max_output_characters: int,
    extract_pdf_text: bool = False,
    require_all_pdf_pages: bool = False,
    sample: SampleScan | None = None,
) -> str | bytes:
    """Extract bounded content using the parser for the file extension."""
    extension = PurePath(filename).suffix.lower()
    try:
        if extension in _ZIP_SOURCE_EXTENSIONS:
            _validate_zip_archive(data)
        if extension == ".pdf":
            if not data:
                raise SourceExtractionError("The PDF source is empty.")
            if extract_pdf_text:
                pages = extract_pdf_pages(data, max_output_characters)
                if require_all_pdf_pages and (not pages or not all(pages)):
                    return data
                return _render_pdf_pages(pages, max_output_characters)
            if len(data) > max_output_characters:
                raise SourceExtractionError(
                    "The source content exceeds the allowed limit."
                )
            return data
        if extension in {".txt", ".md", ".vtt", ".srt"}:
            return _text(data, max_output_characters)
        if extension in {".htm", ".html"}:
            return _html(data, max_output_characters)
        if extension == ".csv":
            return _csv(data, max_output_characters, sample)
        if extension == ".json":
            return _json(data, max_output_characters)
        if extension == ".docx":
            return _docx(data, max_output_characters)
        if extension == ".xlsx":
            return _xlsx(data, max_output_characters, sample)
        if extension == ".xls":
            return _xls(data, max_output_characters)
        if extension == ".pptx":
            return _pptx(data, max_output_characters)
        if extension == ".vsdx":
            return _vsdx(data, max_output_characters)
    except SourceExtractionError:
        raise
    except Exception as exc:
        raise SourceExtractionError("The source could not be read safely.") from exc
    raise SourceExtractionError("The source format is not supported.")


def extract_pdf_pages(data: bytes, max_output_characters: int) -> tuple[str, ...]:
    """Extract each searchable PDF page while retaining empty-page positions."""
    try:
        reader = PdfReader(BytesIO(data))
        pages: list[str] = []
        total = 0
        for page_no, page in enumerate(reader.pages, start=1):
            try:
                text = (page.extract_text() or "").strip()
            except Exception:
                text = ""
            if text:
                total += len(f"Page {page_no}\n{text}") + (2 if pages else 0)
            if total > max_output_characters:
                raise SourceExtractionError(
                    "The source content exceeds the allowed limit."
                )
            pages.append(text)
        return tuple(pages)
    except SourceExtractionError:
        raise
    except Exception as exc:
        raise SourceExtractionError("The source could not be read safely.") from exc


def _render_pdf_pages(pages: tuple[str, ...], max_characters: int) -> str:
    """Render searchable PDF pages without losing their original page numbers."""
    output = _BoundedTextBuilder(max_characters)
    for page_no, text in enumerate(pages, start=1):
        if text:
            output.append(f"Page {page_no}\n{text}", separator="\n\n")
    return output.build()


def label_untrusted_text(text: str) -> str:
    """Wrap extracted text with an explicit untrusted-data warning."""
    return f"{UNTRUSTED_SOURCE_NOTICE}\n\nBEGIN SOURCE DATA\n{text}\nEND SOURCE DATA"


def _validate_zip_archive(data: bytes) -> None:
    """Reject invalid, encrypted, oversized, or suspicious ZIP archives."""
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
    except zipfile.BadZipFile as exc:
        raise SourceExtractionError("The source archive is invalid.") from exc

    if len(members) > _MAX_ARCHIVE_MEMBERS:
        raise SourceExtractionError("The source archive has too many entries.")

    expanded_bytes = 0
    for member in members:
        if member.flag_bits & 0x1:
            raise SourceExtractionError("Encrypted source archives are not supported.")
        expanded_bytes += member.file_size
        if expanded_bytes > _MAX_ARCHIVE_EXPANDED_BYTES:
            raise SourceExtractionError(
                "The source archive expands beyond the allowed limit."
            )
        if member.file_size < _MIN_SUSPICIOUS_MEMBER_BYTES:
            continue
        ratio = member.file_size / max(member.compress_size, 1)
        if ratio > _MAX_ARCHIVE_COMPRESSION_RATIO:
            raise SourceExtractionError(
                "The source archive has a suspicious expansion ratio."
            )


def _decode(data: bytes) -> str:
    """Decode UTF-8 text while accepting an optional byte-order mark."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SourceExtractionError("The text source must use UTF-8 encoding.") from exc


def _normalize(text: str) -> str:
    """Normalize line endings and reject empty readable content."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    normalized = "\n".join(line.rstrip() for line in normalized.split("\n")).strip()
    if not normalized:
        raise SourceExtractionError("The source contains no readable content.")
    return normalized


def _bounded_normalize(text: str, max_characters: int) -> str:
    """Enforce a character limit before normalizing text."""
    if len(text) > max_characters:
        raise SourceExtractionError("The source content exceeds the allowed limit.")
    return _normalize(text)


def _text(data: bytes, max_characters: int) -> str:
    """Decode and normalize a bounded plain-text source."""
    return _bounded_normalize(_decode(data), max_characters)


_HTML_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "br",
        "dd",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "tr",
        "ul",
    }
)
_HTML_IGNORED_TAGS = frozenset({"noscript", "script", "style", "svg", "template"})


class _HTMLTextExtractor(HTMLParser):
    """Collect visible HTML text without executing or retaining active content."""

    def __init__(self, max_characters: int) -> None:
        """Initialize a bounded visible-text collector."""
        super().__init__(convert_charrefs=True)
        self._output = _BoundedTextBuilder(max_characters)
        self._ignored_depth = 0
        self._block_boundary = False

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        """Track ignored regions and visible block boundaries."""
        del attrs
        if tag in _HTML_IGNORED_TAGS:
            self._ignored_depth += 1
            return
        if not self._ignored_depth and tag in _HTML_BLOCK_TAGS:
            self._block_boundary = True

    def handle_startendtag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        """Process a self-closing tag without leaving ignored state active."""
        self.handle_starttag(tag, attrs)
        if tag in _HTML_IGNORED_TAGS:
            self._ignored_depth -= 1

    def handle_endtag(self, tag: str) -> None:
        """Close ignored regions and visible block boundaries."""
        if tag in _HTML_IGNORED_TAGS:
            self._ignored_depth = max(0, self._ignored_depth - 1)
            return
        if not self._ignored_depth and tag in _HTML_BLOCK_TAGS:
            self._block_boundary = True

    def handle_data(self, data: str) -> None:
        """Append normalized visible character data within the output bound."""
        if self._ignored_depth:
            return
        visible = re.sub(r"\s+", " ", data).strip()
        if not visible:
            return
        self._output.append(
            visible,
            separator="\n" if self._block_boundary else " ",
        )
        self._block_boundary = False

    def build(self) -> str:
        """Return normalized visible text or reject an empty document."""
        return self._output.build()


def _html(data: bytes, max_characters: int) -> str:
    """Extract bounded visible text from an HTML source."""
    parser = _HTMLTextExtractor(max_characters)
    parser.feed(_decode(data))
    parser.close()
    return parser.build()


def _csv(data: bytes, max_characters: int, sample: SampleScan | None = None) -> str:
    """Parse and re-render bounded CSV content row by row."""
    decoded = _bounded_normalize(_decode(data), max_characters)
    source = StringIO(decoded, newline="")
    output = _BoundedTextBuilder(max_characters)
    for number, row in enumerate(csv.reader(source), 1):
        if sample is not None:
            sample.add(None, number, row)
        row_output = StringIO(newline="")
        csv.writer(row_output, lineterminator="").writerow(row)
        output.append(row_output.getvalue())
    return output.build()


def _json(data: bytes, max_characters: int) -> str:
    """Parse and pretty-print bounded JSON content."""
    decoded = _bounded_normalize(_decode(data), max_characters)
    try:
        value = json.loads(decoded)
    except json.JSONDecodeError as exc:
        raise SourceExtractionError("The JSON source is invalid.") from exc
    output = _BoundedTextBuilder(max_characters)
    encoder = json.JSONEncoder(ensure_ascii=False, indent=2)
    for part in encoder.iterencode(value):
        output.append(part, separator="")
    return output.build()


def _docx(data: bytes, max_characters: int) -> str:
    """Extract bounded paragraphs and tables from a DOCX document."""
    document = Document(BytesIO(data))
    output = _BoundedTextBuilder(max_characters)
    table_no = 0
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            text = block.text.strip()
            style = block.style.name if block.style else ""
            heading = re.fullmatch(r"Heading ([1-6])", style or "", re.I)
            if heading and text:
                text = "#" * int(heading[1]) + " " + text
            output.append(text, separator="\n\n")
            continue
        table_no += 1
        table_output = _BoundedTextBuilder(max_characters)
        for row in block.rows:
            table_output.append("\t".join(cell.text.strip() for cell in row.cells))
        try:
            body = table_output.build()
        except SourceExtractionError:
            continue
        output.append(f"Table {table_no}\n{body}", separator="\n\n")
    return output.build()


def _xlsx(data: bytes, max_characters: int, sample: SampleScan | None = None) -> str:
    """Extract visible worksheets and stable row numbers from XLSX data."""
    workbook = load_workbook(BytesIO(data), read_only=True, data_only=False)
    try:
        output = _BoundedTextBuilder(max_characters)
        for sheet in workbook.worksheets:
            if sheet.sheet_state != "visible":
                continue
            sheet_output = _BoundedTextBuilder(max_characters)
            for row_number, row in enumerate(sheet.iter_rows(), start=1):
                if sample is not None:
                    sample.add(
                        sheet.title,
                        row_number,
                        [c.value for c in row],
                        [c.number_format for c in row],
                    )
                value = "\t".join(
                    _display_value(c.value, c.number_format) for c in row
                ).rstrip()
                if value:
                    sheet_output.append(f"Row {row_number}\t{value}")
            try:
                body = sheet_output.build()
            except SourceExtractionError:
                continue
            output.append(f"Worksheet: {sheet.title}\n{body}", separator="\n\n")
        return output.build()
    finally:
        workbook.close()


def _xls(data: bytes, max_characters: int) -> str:
    """Extract visible worksheets from binary or XML XLS data."""
    if data.lstrip().startswith(b"<"):
        return _spreadsheet_xml(data, max_characters)
    workbook = xlrd.open_workbook(file_contents=data, on_demand=True)
    try:
        output = _BoundedTextBuilder(max_characters)
        for sheet in workbook.sheets():
            if getattr(sheet, "visibility", 0) != 0:
                continue
            sheet_output = _BoundedTextBuilder(max_characters)
            for row in range(sheet.nrows):
                value = "\t".join(
                    _display_value(sheet.cell_value(row, col))
                    for col in range(sheet.ncols)
                ).rstrip()
                sheet_output.append(value)
            try:
                body = sheet_output.build()
            except SourceExtractionError:
                continue
            output.append(f"Worksheet: {sheet.name}\n{body}", separator="\n\n")
        return output.build()
    finally:
        workbook.release_resources()


def _spreadsheet_xml(data: bytes, max_characters: int) -> str:
    """Extract visible worksheets from legacy Spreadsheet XML."""
    root = ElementTree.fromstring(data)
    output = _BoundedTextBuilder(max_characters)
    for worksheet in root.iter():
        if _local_name(worksheet.tag) != "Worksheet":
            continue
        if not _spreadsheet_xml_sheet_is_visible(worksheet):
            continue
        name = next(
            (
                value
                for key, value in worksheet.attrib.items()
                if _local_name(key) == "Name"
            ),
            "Sheet",
        )
        sheet_output = _BoundedTextBuilder(max_characters)
        for row in worksheet.iter():
            if _local_name(row.tag) != "Row":
                continue
            values = [
                "".join(cell.itertext()).strip()
                for cell in row
                if _local_name(cell.tag) == "Cell"
            ]
            if any(values):
                sheet_output.append("\t".join(values).rstrip())
        try:
            body = sheet_output.build()
        except SourceExtractionError:
            continue
        output.append(f"Worksheet: {name}\n{body}", separator="\n\n")
    return output.build()


def _spreadsheet_xml_sheet_is_visible(worksheet: object) -> bool:
    """Return whether a legacy XML worksheet is marked visible."""
    attributes = getattr(worksheet, "attrib", {})
    for key, value in attributes.items():
        if _local_name(key) == "Visible" and str(value).lower() != "sheetvisible":
            return False
    for element in worksheet.iter():
        if _local_name(element.tag) != "Visible":
            continue
        if (element.text or "").strip().lower() != "sheetvisible":
            return False
    return True


def _pptx(data: bytes, max_characters: int) -> str:
    """Extract bounded slide text and table cells from a presentation."""
    presentation = Presentation(BytesIO(data))
    output = _BoundedTextBuilder(max_characters)
    for slide_no, slide in enumerate(presentation.slides, start=1):
        slide_output = _BoundedTextBuilder(max_characters)
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                slide_output.append(shape.text.strip())
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    slide_output.append(
                        "\t".join(cell.text.strip() for cell in row.cells)
                    )
        try:
            body = slide_output.build()
        except SourceExtractionError:
            continue
        output.append(f"Slide {slide_no}\n{body}", separator="\n\n")
    return output.build()


def _vsdx(data: bytes, max_characters: int) -> str:
    """Extract bounded text labels from Visio page XML."""
    output = _BoundedTextBuilder(max_characters)
    output.append(
        "VSDX boundary: text labels were extracted; diagram geometry and visual "
        "meaning were not interpreted."
    )
    with zipfile.ZipFile(BytesIO(data)) as archive:
        page_names = sorted(
            name
            for name in archive.namelist()
            if name.startswith("visio/pages/") and name.endswith(".xml")
        )
        for name in page_names:
            root = ElementTree.fromstring(archive.read(name))
            for element in root.iter():
                if _local_name(element.tag) != "Text":
                    continue
                output.append("".join(element.itertext()).strip())
    return output.build()


def _local_name(value: str) -> str:
    """Remove an XML namespace from a tag or attribute name."""
    return value.rsplit("}", 1)[-1]


def _display_value(value: object, number_format: str | None = None) -> str:
    """Convert value into a safe display value."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if (
        type(value) is int
        and value >= 0
        and number_format
        and 1 < len(number_format) <= 255
        and not number_format.strip("0")
    ):
        return str(value).zfill(len(number_format))
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
