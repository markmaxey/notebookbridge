Feature: Iteration 13 adapters fault and security audit
  As a NotebookBridge maintainer
  I want adapter boundary, injection, coercion, and resource-leak bugs fixed
  So that ingestion and scheduling remain safe under malformed inputs

  Scenario: TrayScheduler rejects boolean interval_seconds
    Given a TrayScheduler interval of boolean True
    When the TrayScheduler is constructed
    Then a ValueError is raised containing "positive number"

  Scenario: GmailAttachmentScraper disconnects created client on unexpected login error
    Given a GmailAttachmentScraper whose IMAP login raises RuntimeError
    When connect is called
    Then the RuntimeError is propagated and the IMAP client is disconnected

  Scenario: GmailAttachmentScraper rejects CR-LF and null bytes in select_folder
    Given a GmailAttachmentScraper with a mock IMAP client
    When select_folder is called with control characters
    Then a ValueError is raised containing "control characters"

  Scenario: GmailAttachmentScraper escapes embedded quotes in select_folder
    Given a GmailAttachmentScraper with a mock IMAP client
    When select_folder is called with an embedded quote folder name
    Then the IMAP select command receives escaped quotes

  Scenario: GmailAttachmentScraper rejects CR-LF and null bytes in fetch_attachments query
    Given a GmailAttachmentScraper with a mock IMAP client
    When fetch_attachments is called with a CR-LF query
    Then a ValueError is raised containing "control characters"

  Scenario: GmailAttachmentScraper handles non-UTF-8 message ID bytes safely
    Given a GmailAttachmentScraper returning invalid UTF-8 message ID bytes
    When fetch_attachments is called
    Then it completes without raising UnicodeDecodeError

  Scenario: GmailAttachmentScraper decodes non-string Header objects safely
    Given a GmailAttachmentScraper decoding an email Header object
    When _decode_header is invoked
    Then it returns the decoded string without raising

  Scenario: CloudSyncGateway rejects cloud_target_dir inside or equal to archive_dir
    Given a CloudSyncGateway profile whose cloud_target_dir is inside archive_dir
    When sync_archive_to_cloud is called
    Then a ValueError is raised and the nested target directory is not created

  Scenario: DynamicWebScraper rejects non-string URL with ValidationError
    Given a DynamicWebScraper instance
    When _validate_url is called with an integer URL
    Then a ValidationError is raised

  Scenario: DynamicWebScraper checks private IP before calling policy.can_fetch
    Given a DynamicWebScraper with a tracking crawl policy
    When _validate_url is called with a loopback IP URL
    Then a ValidationError is raised without calling policy.can_fetch

  Scenario: OCREngineAdapter rejects non-finite and boolean contrast_factor values
    Given an OCREngineAdapter and a small PNG image
    When preprocess_image is called with NaN, Inf, negative, and boolean contrast factors
    Then each invalid contrast_factor raises ValueError
