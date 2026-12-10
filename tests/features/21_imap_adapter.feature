Feature: Universal IMAP Email Gateway Adapter
  Scenario: Parsing an email MIME message into EmailMessageSummary and SourceDocument
    Given a raw MIME email string containing sender "auth@notebooklm.google.com", subject "Your Verification Code", and 6-digit code "849201"
    When parsed by IMAPEmailAdapter helper methods
    Then the returned EmailMessageSummary should contain sender, subject, body, and extracted code "849201"

  Scenario: Extracting magic link URL from registration verification email
    Given an EmailMessageSummary containing a magic link "https://notebooklm.google.com/verify?token=abc123xyz"
    When extract_magic_link is called
    Then it should return "https://notebooklm.google.com/verify?token=abc123xyz"

  Scenario: Searching inbox with mock IMAP client returns matching messages
    Given an IMAPEmailAdapter connected with a mock IMAP server containing 2 verification emails
    When searching inbox for sender "auth@notebooklm.google.com"
    Then it should return 2 EmailMessageSummary results

  Scenario: Failing to find verification code in message body raises VerificationCodeNotFoundError
    Given an EmailMessageSummary with body text containing no 6-digit numbers or links
    When extract_verification_code is called
    Then it should raise VerificationCodeNotFoundError

  Scenario: Connection or authentication failure raises appropriate exceptions
    Given an IMAPEmailAdapter configured with invalid credentials
    When connecting to the IMAP server
    Then an IMAPAuthenticationError should be raised

  Scenario: Converting email summary with attachment to SourceDocument list
    Given an EmailMessageSummary with body text and an attachment named "notes.txt"
    When convert_to_source_documents is called
    Then it should return 2 SourceDocument objects
