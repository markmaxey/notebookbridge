Feature: WS-A spotted risks matrix for HTML cleaner, Gmail MIME, Obsidian wikilinks, and cloud placeholders

  Scenario: Short HTML paragraph with inline bold text is preserved
    Given a raw HTML email body "<p>Hello <b>World</b></p>"
    When clean_html_to_markdown is called on the raw HTML body
    Then the cleaned markdown is non-empty and contains "Hello" and "World"

  Scenario: Short plain notice Approved is preserved
    Given a raw HTML email body "Approved."
    When clean_html_to_markdown is called on the raw HTML body
    Then the cleaned markdown is non-empty and contains "Approved."

  Scenario: Short plain notice See attached is preserved
    Given a raw HTML email body "See attached."
    When clean_html_to_markdown is called on the raw HTML body
    Then the cleaned markdown is non-empty and contains "See attached."

  Scenario: Single-sentence HTML notice is preserved
    Given a raw HTML email body "<html><body><p>Meeting moved to Thursday at 3 PM.</p></body></html>"
    When clean_html_to_markdown is called on the raw HTML body
    Then the cleaned markdown is non-empty and contains "Meeting moved to Thursday at 3 PM."

  Scenario: Capitalized Content-Disposition Attachment without filename is captured as an attachment
    Given a raw MIME email with capitalized Content-Disposition Attachment and no filename
    When GmailAttachmentScraper parses the raw email
    Then one attachment document is returned with is_attachment true and default name "attachment"

  Scenario: RFC 2047 UTF-8 Base64 encoded subject and filename are decoded
    Given a raw MIME email with RFC 2047 UTF-8 Base64 encoded subject and filename
    When GmailAttachmentScraper parses the raw email
    Then the parsed body subject and attachment filename are decoded UTF-8 text

  Scenario: RFC 2047 unknown charset Q-encoded subject and filename degrade gracefully
    Given a raw MIME email with RFC 2047 x-unknown Q-encoded subject and filename
    When GmailAttachmentScraper parses the raw email
    Then parsing succeeds with a non-empty subject and attachment filename

  Scenario: Nested message rfc822 forwarded email preserves outer body
    Given a raw MIME email containing a nested message/rfc822 forwarded email
    When GmailAttachmentScraper parses the raw email
    Then the outer body document contains the outer message text and not only the forwarded text

  Scenario: MIME email missing Content-Type header defaults cleanly to text plain body
    Given a raw MIME email with no Content-Type header
    When GmailAttachmentScraper parses the raw email
    Then the body document contains the plain text email content

  Scenario: Base64 email body with invalid padding and whitespace is parsed cleanly
    Given a raw MIME email whose base64 text body has invalid padding and whitespace
    When GmailAttachmentScraper parses the raw email
    Then parsing succeeds and returns a body document without raising

  Scenario: Breadcrumb regex does not rewrite technical comparison prose into wikilinks
    Given an ObsidianExporter converting technical comparison prose
    When convert_wikilinks is called on the technical comparison prose
    Then none of "if latency > 100ms", "a > b and c > d", or "score > 0.8" are rewritten with wikilinks

  Scenario: Breadcrumb regex does not rewrite content inside fenced code blocks
    Given an ObsidianExporter converting markdown with a fenced code block containing greater-than syntax
    When convert_wikilinks is called on the fenced code block markdown
    Then the content inside the fenced code block is preserved verbatim

  Scenario: Breadcrumb regex does not rewrite content inside inline backticks
    Given an ObsidianExporter converting markdown with inline backticks containing greater-than syntax
    When convert_wikilinks is called on the inline backtick markdown
    Then the content inside inline backticks is preserved verbatim

  Scenario: Genuine breadcrumb syntax is still converted to wikilinks
    Given an ObsidianExporter converting genuine breadcrumb prose "Navigate to Section A > Topic B now."
    When convert_wikilinks is called on the genuine breadcrumb prose
    Then the output contains "[[Section A]] > [[Topic B]]"

  Scenario: scan_local_paths skips entries when Path.is_file raises PermissionError
    Given a temporary folder with a regular file and a probe file whose is_file raises PermissionError
    When scan_local_paths scans the paths
    Then no exception is raised and only the healthy file is returned as a candidate

  Scenario: scan_local_paths skips entries when Path.is_file raises ENAMETOOLONG
    Given a temporary folder with a regular file and a probe file whose is_file raises ENAMETOOLONG
    When scan_local_paths scans the paths
    Then no exception is raised and only the healthy file is returned as a candidate

  Scenario: scan_local_paths skips entries when Path.is_file raises EINVAL
    Given a temporary folder with a regular file and a probe file whose is_file raises EINVAL
    When scan_local_paths scans the paths
    Then no exception is raised and only the healthy file is returned as a candidate

  Scenario: scan_local_paths skips entries when Path.stat raises OS errors
    Given a temporary folder with a regular file and a probe file whose stat raises PermissionError, ENAMETOOLONG, or EINVAL
    When scan_local_paths scans the paths across all stat errors
    Then no exception is raised and only the healthy file is returned as a candidate

  Scenario: scan_local_folder skips entries when Path.is_file raises OS errors
    Given a temporary folder with a healthy file and a probe file whose is_file raises PermissionError, ENAMETOOLONG, or EINVAL
    When scan_local_folder scans the folder across all is_file errors
    Then no exception is raised and only the healthy file is returned as a candidate

  Scenario: scan_local_folder skips entries when Path.stat raises OS errors
    Given a temporary folder with a healthy file and a probe file whose stat raises PermissionError, ENAMETOOLONG, or EINVAL
    When scan_local_folder scans the folder across all stat errors
    Then no exception is raised and only the healthy file is returned as a candidate
