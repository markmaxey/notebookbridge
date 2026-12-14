"""BDD step definitions for Gmail Sent Mail and Email Attachment Scraper feature."""

from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.adapters.gmail_scraper import GmailAttachmentScraper

if TYPE_CHECKING:
    from notebookbridge.domain.models import SourceDocument

scenarios("../../features/sources_discovery/gmail_attachments.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a GmailAttachmentScraper connected to a mock IMAP server", target_fixture="context")
def given_scraper_with_mock_imap() -> dict[str, Any]:
    mock_client = MagicMock()
    mock_client.select.return_value = ("OK", [b"1"])
    mock_client.search.return_value = ("OK", [b"1"])

    scraper = GmailAttachmentScraper(
        username="user@gmail.com",
        password="secret_password",  # noqa: S106 # pragma: allowlist secret
        client=mock_client,
    )
    return {"scraper": scraper, "mock_client": mock_client}


@when(parsers.parse('selecting the folder "{folder_name}"'))
def when_selecting_folder(context: dict[str, Any], folder_name: str) -> None:
    scraper: GmailAttachmentScraper = context["scraper"]
    context["select_result"] = scraper.select_folder(folder_name)
    context["selected_folder"] = folder_name


@then(
    parsers.parse(
        'folder selection should succeed and target folder "{folder_name}" should be selected'
    )
)
def then_folder_selection_succeeded(context: dict[str, Any], folder_name: str) -> None:
    assert context["select_result"] is True
    assert folder_name == context["selected_folder"]
    mock_client: MagicMock = context["mock_client"]
    mock_client.select.assert_called()


@given(
    'a raw multipart MIME email in "[Gmail]/Sent Mail" containing body text and attachments '
    '"report.pdf", "doc.docx", "data.xlsx", "slides.pptx", and "photo.png"',
    target_fixture="context",
)
def given_raw_multipart_mime_email() -> dict[str, Any]:
    msg = MIMEMultipart()
    msg["From"] = "sender@gmail.com"
    msg["Subject"] = "Quarterly Report & Assets"
    msg["Date"] = "Thu, 10 Dec 2026 12:00:00 +0000"

    msg.attach(MIMEText("Here are the quarterly attachments and notes.", "plain"))

    pdf_part = MIMEApplication(b"%PDF-1.4 sample pdf binary stream", _subtype="pdf")
    pdf_part.add_header("Content-Disposition", "attachment", filename="report.pdf")
    msg.attach(pdf_part)

    docx_part = MIMEApplication(
        b"PK\x03\x04 docx sample content",
        _subtype="vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    docx_part.add_header("Content-Disposition", "attachment", filename="doc.docx")
    msg.attach(docx_part)

    xlsx_part = MIMEApplication(
        b"PK\x03\x04 xlsx sample content",
        _subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    xlsx_part.add_header("Content-Disposition", "attachment", filename="data.xlsx")
    msg.attach(xlsx_part)

    pptx_part = MIMEApplication(
        b"PK\x03\x04 pptx sample content",
        _subtype="vnd.openxmlformats-officedocument.presentationml.presentation",
    )
    pptx_part.add_header("Content-Disposition", "attachment", filename="slides.pptx")
    msg.attach(pptx_part)

    img_part = MIMEImage(b"\x89PNG\r\n\x1a\n png bytes", _subtype="png")
    img_part.add_header("Content-Disposition", "attachment", filename="photo.png")
    msg.attach(img_part)

    raw_bytes = msg.as_bytes()

    mock_client = MagicMock()
    mock_client.select.return_value = ("OK", [b"1"])
    mock_client.search.return_value = ("OK", [b"101"])
    mock_client.fetch.return_value = ("OK", [(b"101 (RFC822)", raw_bytes)])

    scraper = GmailAttachmentScraper(
        username="user@gmail.com",
        password="secret_password",  # noqa: S106 # pragma: allowlist secret
        client=mock_client,
    )

    return {
        "scraper": scraper,
        "mock_client": mock_client,
        "raw_bytes": raw_bytes,
    }


@when(parsers.parse('GmailAttachmentScraper fetches attachments from folder "{folder_name}"'))
def when_fetch_attachments(context: dict[str, Any], folder_name: str) -> None:
    scraper: GmailAttachmentScraper = context["scraper"]
    context["docs"] = scraper.fetch_attachments(folder_name=folder_name, include_body=True)


@then(
    parsers.parse(
        "{count:d} SourceDocument objects should be produced including body and "
        "{att_count:d} attachments"
    )
)
def then_check_doc_count(context: dict[str, Any], count: int, att_count: int) -> None:
    docs: list[SourceDocument] = context["docs"]
    assert len(docs) == count
    attachments = [d for d in docs if d.is_attachment]
    assert len(attachments) == att_count


@then("every attachment document should have is_attachment set to True")
def then_every_attachment_flag_true(context: dict[str, Any]) -> None:
    docs: list[SourceDocument] = context["docs"]
    attachments = [d for d in docs if d.id != "gmail_101_body"]
    for att in attachments:
        assert att.is_attachment is True


@then(
    "attachment documents should contain correct metadata for filename, content_type, "
    "file_size, sender, subject, and date"
)
def then_check_attachment_metadata(context: dict[str, Any]) -> None:
    docs: list[SourceDocument] = context["docs"]
    attachment_map = {d.filename: d for d in docs if d.is_attachment}

    assert "report.pdf" in attachment_map
    pdf_doc = attachment_map["report.pdf"]
    assert pdf_doc.metadata.filename == "report.pdf"
    assert "pdf" in pdf_doc.metadata.content_type.lower()
    assert pdf_doc.metadata.file_size > 0
    assert pdf_doc.metadata.sender == "sender@gmail.com"
    assert pdf_doc.metadata.subject == "Quarterly Report & Assets"
    assert pdf_doc.metadata.date == "Thu, 10 Dec 2026 12:00:00 +0000"

    assert "doc.docx" in attachment_map
    assert "data.xlsx" in attachment_map
    assert "slides.pptx" in attachment_map
    assert "photo.png" in attachment_map
    assert "png" in attachment_map["photo.png"].metadata.content_type.lower()
