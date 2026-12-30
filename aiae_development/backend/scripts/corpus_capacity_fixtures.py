"""Generate matched searchable or raster-only PDF fixtures with known outcomes."""

import hashlib
import zlib
from functools import lru_cache

from PIL import Image, ImageDraw

FILLER = (
    "Operational reference material for the controlled inventory exercise. "
    "This paragraph contains background notes."
)
UNCHANGED = tuple([FILLER] * 18)
FOLLOW = "Continuation: deny release until the review ends."
HEADER = "Decision | Status | Result"


def page_lines(doc: int, page: int, count: int, change: str = "") -> tuple[str, ...]:
    """Seed named rules, cross-page obligations, conflicts and exceptions."""
    marks = []
    if page == 1:
        marks = [f"REQ-{doc:03d}: Use POL-001 when approving request {doc}."]
        if doc == 1:
            action = "Deny" if change == "shared" else "Permit"
            marks.append(f"POL-001: {action} release by an assigned reviewer.")
        if doc == 2:
            marks.append("POL-001: Never release a suspended record.")
    if page == count // 2:
        marks = [
            f"BR-{doc:03d}: When review is pending, "
            "apply the condition on the next page."
        ]
    if page == count // 2 + 1:
        marks = [FOLLOW]
    if page == count - 1:
        marks = [HEADER, f"AC-{doc:03d} | pending | deny"]
    if page == count:
        label = (
            "archived and withdrawn" if change == "local" and doc == 3 else "archived"
        )
        marks = [f"FR-{doc:03d}: Exclude {label} requests from release."]
    # A common background carries no additional obligations. Its repeated
    # instances still count as different original pages and source positions.
    return tuple(marks) + UNCHANGED


@lru_cache(maxsize=1000)
def picture(lines: tuple[str, ...]) -> tuple[bytes, str]:
    """Render original text to true image pixels for the scanned counterpart."""
    img = Image.new("L", (960, 700), 255)
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        draw.text((12, 12 + i * 20), line, fill=0)
    raster = zlib.compress(img.tobytes(), 1)
    return raster, hashlib.sha256(raster).hexdigest()


def fixture_pdf(
    doc: int, pages: int, scanned: bool, *, change: str = ""
) -> tuple[bytes, dict[str, str]]:
    """Write a genuine PDF with stable source bytes, page order and seeded controls."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    def add(body: bytes) -> int:
        """Append a PDF object and return its indirect reference number."""
        objects.append(body)
        return len(objects)

    def stream(data: bytes, attrs: bytes = b"") -> bytes:
        """Wrap image or text content in a PDF stream dictionary."""
        return (
            b"<< "
            + attrs
            + b" /Length "
            + str(len(data)).encode()
            + b" >>\nstream\n"
            + data
            + b"\nendstream"
        )

    page_ids, inventory = [], {}
    variants = {}
    for page in range(1, pages + 1):
        lines = page_lines(doc, page, pages, change)
        if lines not in variants:
            if scanned:
                raster, digest = picture(lines)
                inventory[digest] = "\n".join(lines)
                image = add(
                    stream(
                        raster,
                        b"/Type /XObject /Subtype /Image /Width 960 /Height 700 "
                        b"/ColorSpace /DeviceGray /BitsPerComponent 8 "
                        b"/Filter /FlateDecode",
                    )
                )
                content = add(stream(b"q 690 0 0 500 0 90 cm /Image1 Do Q"))
                resources = f"<< /XObject << /Image1 {image} 0 R >> >>"
            else:
                body = (
                    b"BT /F1 8 Tf 11 TL 12 770 Td\n"
                    + b"\n".join(b"(" + line.encode() + b") Tj T*" for line in lines)
                    + b"\nET"
                )
                content = add(stream(body))
                resources = "<< /Font << /F1 3 0 R >> >>"
            variants[lines] = (content, resources)
        content, resources = variants[lines]
        page_ids.append(
            add(
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 700 800] "
                    f"/Resources {resources} /Contents {content} 0 R >>"
                ).encode()
            )
        )
    children = " ".join(f"{x} 0 R" for x in page_ids)
    objects[1] = f"<< /Type /Pages /Count {pages} /Kids [{children}] >>".encode()
    result = bytearray(b"%PDF-1.4\n")
    positions = []
    for i, data in enumerate(objects, 1):
        positions.append(len(result))
        result.extend(f"{i} 0 obj\n".encode() + data + b"\nendobj\n")
    offset = len(result)
    result.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for p in positions:
        result.extend(f"{p:010d} 00000 n \n".encode())
    result.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{offset}\n%%EOF\n"
        ).encode()
    )
    return bytes(result), inventory
