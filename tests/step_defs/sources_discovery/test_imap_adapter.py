"""BDD step definitions for IMAP Email Gateway Adapter feature."""

import imaplib
from typing import Any
from unittest.mock import MagicMock

from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.imap_adapter import (
    EmailMessageSummary,
    IMAPAdapterError,
    IMAPAuthenticationError,
    IMAPEmailAdapter,
    IMAPProvider,
    VerificationCodeNotFoundError,
)
from notebookbridge.domain.models import SourceDocument

scenarios("../../features/sources_discovery/imap_adapter.feature")


@given(
    'a raw MIME email string containing sender "auth@notebooklm.google.com", '
    'subject "Your Verification Code", and 6-digit code "849201"',
    target_fixture="context",
)
def given_raw_mime_email() -> dict[str, Any]:
    raw_mime = (
        "From: auth@notebooklm.google.com\n"
        "To: user@example.com\n"
        "Subject: Your Verification Code\n"
        "Date: Wed, 09 Dec 2026 12:00:00 +0000\n"
        "Message-ID: <msg123@notebooklm.google.com>\n"
        "Content-Type: text/plain; charset=utf-8\n"
        "\n"
        "Welcome! Your verification code is 849201. Please enter it to complete registration.\n"
    )
    return {
        "raw_mime": raw_mime,
        "adapter": IMAPEmailAdapter("user@gmail.com", "secret"),  # pragma: allowlist secret
    }


@when("parsed by IMAPEmailAdapter helper methods")
def when_parsed_by_helper_methods(context: dict[str, Any]) -> None:
    adapter: IMAPEmailAdapter = context["adapter"]
    summary = adapter.parse_raw_mime(context["raw_mime"], message_id="msg123")
    context["summary"] = summary
    context["extracted_code"] = adapter.extract_verification_code(summary)


@then(
    "the returned EmailMessageSummary should contain sender, subject, body, "
    'and extracted code "849201"'
)
def then_check_summary_and_code(context: dict[str, Any]) -> None:
    summary: EmailMessageSummary = context["summary"]
    extracted_code: str = context["extracted_code"]

    assert "auth@notebooklm.google.com" in summary.sender
    assert summary.subject == "Your Verification Code"
    assert "849201" in summary.body_text
    assert extracted_code == "849201"


@given(
    'an EmailMessageSummary containing a magic link "https://notebooklm.google.com/verify?token=abc123xyz"',
    target_fixture="context",
)
def given_summary_with_magic_link() -> dict[str, Any]:
    summary = EmailMessageSummary(
        message_id="msg456",
        sender="auth@notebooklm.google.com",
        subject="Verify your email address",
        date="Wed, 09 Dec 2026 12:00:00 +0000",
        body_text="Click here to verify: https://notebooklm.google.com/verify?token=abc123xyz",
    )
    return {
        "summary": summary,
        "adapter": IMAPEmailAdapter("user@gmail.com", "secret"),  # pragma: allowlist secret
    }


@when("extract_magic_link is called")
def when_extract_magic_link_called(context: dict[str, Any]) -> None:
    adapter: IMAPEmailAdapter = context["adapter"]
    context["extracted_link"] = adapter.extract_magic_link(context["summary"])


@then('it should return "https://notebooklm.google.com/verify?token=abc123xyz"')
def then_check_extracted_link(context: dict[str, Any]) -> None:
    assert context["extracted_link"] == "https://notebooklm.google.com/verify?token=abc123xyz"


@given(
    "an IMAPEmailAdapter connected with a mock IMAP server containing 2 verification emails",
    target_fixture="context",
)
def given_adapter_with_mock_imap_server() -> dict[str, Any]:
    mock_client = MagicMock()
    mock_client.select.return_value = ("OK", [b"2"])
    mock_client.search.return_value = ("OK", [b"1 2"])

    raw_msg1 = (
        b"From: auth@notebooklm.google.com\r\n"
        b"Subject: Code 1\r\n"
        b"Date: Wed, 09 Dec 2026 10:00:00 +0000\r\n\r\n"
        b"Code: 111111"
    )
    raw_msg2 = (
        b"From: auth@notebooklm.google.com\r\n"
        b"Subject: Code 2\r\n"
        b"Date: Wed, 09 Dec 2026 11:00:00 +0000\r\n\r\n"
        b"Code: 222222"
    )

    def mock_fetch(msg_id: bytes | str, _criteria: str) -> tuple[str, list[Any]]:
        msg_str = str(msg_id)
        if "1" in msg_str:
            return ("OK", [(b"1 (RFC822 {100})", raw_msg1)])
        return ("OK", [(b"2 (RFC822 {100})", raw_msg2)])

    mock_client.fetch.side_effect = mock_fetch

    adapter = IMAPEmailAdapter(
        username="user@gmail.com",
        password="pass_val_1234",  # noqa: S106 # pragma: allowlist secret
        provider=IMAPProvider.GMAIL,
        client=mock_client,
    )
    return {"adapter": adapter, "mock_client": mock_client}


@when('searching inbox for sender "auth@notebooklm.google.com"')
def when_searching_inbox(context: dict[str, Any]) -> None:
    adapter: IMAPEmailAdapter = context["adapter"]
    context["results"] = adapter.search_inbox(sender_query="auth@notebooklm.google.com")


@then("it should return 2 EmailMessageSummary results")
def then_check_search_results(context: dict[str, Any]) -> None:
    results: list[EmailMessageSummary] = context["results"]
    assert len(results) == 2
    assert results[0].sender == "auth@notebooklm.google.com"
    assert results[1].sender == "auth@notebooklm.google.com"


@given(
    "an EmailMessageSummary with body text containing no 6-digit numbers or links",
    target_fixture="context",
)
def given_summary_without_code() -> dict[str, Any]:
    summary = EmailMessageSummary(
        message_id="msg789",
        sender="noreply@example.com",
        subject="Newsletter",
        date="Wed, 09 Dec 2026 12:00:00 +0000",
        body_text="Here is your weekly update. No code or links here.",
    )
    return {
        "summary": summary,
        "adapter": IMAPEmailAdapter("user@gmail.com", "secret"),  # pragma: allowlist secret
    }


@when("extract_verification_code is called")
def when_extract_code_called(context: dict[str, Any]) -> None:
    adapter: IMAPEmailAdapter = context["adapter"]
    try:
        context["result"] = adapter.extract_verification_code(context["summary"])
    except VerificationCodeNotFoundError as exc:
        context["error"] = exc


@then("it should raise VerificationCodeNotFoundError")
def then_check_code_not_found(context: dict[str, Any]) -> None:
    assert "error" in context
    assert isinstance(context["error"], VerificationCodeNotFoundError)


@given(
    "an IMAPEmailAdapter configured with invalid credentials",
    target_fixture="context",
)
def given_adapter_invalid_creds() -> dict[str, Any]:
    mock_client = MagicMock()
    mock_client.login.side_effect = imaplib.IMAP4.error("AUTHENTICATIONFAILED Bad credentials")

    adapter = IMAPEmailAdapter(
        username="user@gmail.com",
        password="pass_val_invalid",  # noqa: S106 # pragma: allowlist secret
        provider=IMAPProvider.GMAIL,
        client=mock_client,
    )
    return {"adapter": adapter, "mock_client": mock_client}


@when("connecting to the IMAP server")
def when_connecting_to_server(context: dict[str, Any]) -> None:
    adapter: IMAPEmailAdapter = context["adapter"]
    try:
        adapter.connect()
    except IMAPAdapterError as exc:
        context["error"] = exc


@then("an IMAPAuthenticationError should be raised")
def then_check_auth_error(context: dict[str, Any]) -> None:
    assert "error" in context
    assert isinstance(context["error"], IMAPAuthenticationError)


@given(
    'an EmailMessageSummary with body text and an attachment named "notes.txt"',
    target_fixture="context",
)
def given_summary_with_attachment() -> dict[str, Any]:
    summary = EmailMessageSummary(
        message_id="msg999",
        sender="sender@example.com",
        subject="Attached Notes",
        date="Wed, 09 Dec 2026 12:00:00 +0000",
        body_text="Please find notes attached.",
        attachments=[("notes.txt", b"Attachment content here")],
    )
    return {
        "summary": summary,
        "adapter": IMAPEmailAdapter("user@gmail.com", "secret"),  # pragma: allowlist secret
    }


@when("convert_to_source_documents is called")
def when_convert_to_source_documents_called(context: dict[str, Any]) -> None:
    adapter: IMAPEmailAdapter = context["adapter"]
    context["docs"] = adapter.convert_to_source_documents(context["summary"])


@then("it should return 2 SourceDocument objects")
def then_check_source_documents(context: dict[str, Any]) -> None:
    docs: list[SourceDocument] = context["docs"]
    assert len(docs) == 2
    assert isinstance(docs[0], SourceDocument)
    assert isinstance(docs[1], SourceDocument)
    assert docs[0].title == "Attached Notes"
    assert docs[1].title == "notes.txt"
    assert docs[1].content == "Attachment content here"
