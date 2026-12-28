"""Shared deterministic fixtures for live backend regression tests."""

import textwrap
from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

REGISTER_SECTIONS = (
    (
        "Purpose",
        "One office needs an internal English web app to record supply "
        "requests and manager decisions. The office owner wants a traceable "
        "request history and a predictable approval process. Fulfillment and "
        "inventory are outside this release. Deliver the register as a single "
        "small application.",
    ),
    (
        "Access",
        "Use simulated single sign-on with fixed synthetic accounts for "
        "employees and supplies managers. Each account has a stable "
        "identifier and a display name. Use only the authenticated identity "
        "for access decisions. Do not expose production credentials or "
        "connect to an external identity provider.",
    ),
    (
        "Catalog",
        "Provide three selectable catalog items, pen, folder and notebook. A "
        "request contains exactly one item. Do not accept unknown codes or "
        "inactive choices submitted directly. The catalog is fixed in this "
        "release. There is no catalog maintenance screen, pricing or stock "
        "reservation.",
    ),
    (
        "Request form",
        "An employee enters a whole number from 1 through 20 inclusive and a "
        "mandatory reason with up to 200 characters. Trim surrounding "
        "whitespace and reject blank reasons. Show validation errors inline "
        "and preserve the other entered fields. A rejected form must not "
        "create a record.",
    ),
    (
        "Submission",
        "Create one pending request per submission. Assign an immutable "
        "identifier, record the requester from the session and set the "
        "creation time in UTC. Prevent duplicate submissions on double-click. "
        "A successful retry of the same submission returns the same request "
        "identifier.",
    ),
    (
        "Employee access",
        "Employees see a list of their own requests and may open the details "
        "of any of those requests. Each row shows the identifier, date, item, "
        "quantity and current status. Deny direct access to another "
        "employee's record, including access by guessing its identifier.",
    ),
    (
        "Cancellation",
        "Only the requester can cancel a pending request. Cancellation "
        "records the actor, time and transition and moves the record to "
        "cancelled. If the manager already decided the request, show its "
        "current status. Do not delete the request or rewrite earlier "
        "history.",
    ),
    (
        "Manager review",
        "A supplies manager sees all requests and can approve or reject "
        "pending requests except their own. A rejection needs a nonblank "
        "reason. Store this reason with the decision and show it to the "
        "requester. Do not change a pending request when validation fails.",
    ),
    (
        "Concurrency",
        "Use PostgreSQL. Only the first concurrent decision on a pending "
        "request can succeed. Cancellation and manager decisions compete for "
        "that same pending state. Rejected, approved and cancelled are "
        "terminal states. On conflict refresh the current status and do not "
        "append a second transition.",
    ),
    (
        "Audit",
        "Keep the actor, UTC timestamp, action, old status and new status for "
        "each successful transition for one year. Create the initial entry "
        "together with the pending request. Show history in chronological "
        "order on request details to authorized viewers. History is "
        "read-only.",
    ),
    (
        "Operating limits",
        "Support 20 simultaneous office users. No notifications, external "
        "integrations, inventory changes, payment, analytics or reporting are "
        "in scope. Use synthetic employees, managers and catalog data for all "
        "tests. Use a local development environment with no external "
        "delivery.",
    ),
    (
        "Acceptance",
        "The office owner accepts a release only after automated tests verify "
        "valid and invalid boundaries, duplicate prevention, identity checks, "
        "employee isolation, cancellation, manager self-approval denial, "
        "rejection reasons, competing decisions, immutable terminal states "
        "and audit history. Package the code and test evidence for local "
        "review.",
    ),
)


def register_document() -> bytes:
    """Build twelve readable, short policy sections with unique page headings."""
    pages = []
    for i, (title, body) in enumerate(REGISTER_SECTIONS, 1):
        lines = [
            f"Office supplies register - {i:02} - {title}",
            "",
            *textwrap.wrap(body, width=68),
        ]
        pages.append([f"({line}) Tj T*" for line in lines])
    return _pdf(pages)


def document(pages: int) -> bytes:
    """Build the repeated identifier fixture for extraction timings."""
    return _pdf(
        [
            [
                f"(REQ-{page_no:03}-{i:02} Verify order eligibility "
                f"for policy {i} before dispatch.) Tj T*"
                for i in range(1, 21)
            ]
            for page_no in range(1, pages + 1)
        ]
    )


def _pdf(content_rows: list[list[str]]) -> bytes:
    """Emit searchable pages from fixed ASCII fixture lines."""
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for rows in content_rows:
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        content = DecodedStreamObject()
        content.set_data(
            ("BT /F1 11 Tf 40 740 Td 28 TL " + " ".join(rows) + " ET").encode()
        )
        page[NameObject("/Contents")] = content
    data = BytesIO()
    writer.write(data)
    return data.getvalue()
