Feature: Gmail Sent Mail and Email Attachment Scraper

  Scenario: Selecting IMAP folders and labels
    Given a GmailAttachmentScraper connected to a mock IMAP server
    When selecting the folder "[Gmail]/Sent Mail"
    Then folder selection should succeed and target folder "[Gmail]/Sent Mail" should be selected

  Scenario: Extracting email body and multipart attachments (PDF, DOCX, XLSX, PPTX, images)
    Given a raw multipart MIME email in "[Gmail]/Sent Mail" containing body text and attachments "report.pdf", "doc.docx", "data.xlsx", "slides.pptx", and "photo.png"
    When GmailAttachmentScraper fetches attachments from folder "[Gmail]/Sent Mail"
    Then 6 SourceDocument objects should be produced including body and 5 attachments
    And every attachment document should have is_attachment set to True
    And attachment documents should contain correct metadata for filename, content_type, file_size, sender, subject, and date
