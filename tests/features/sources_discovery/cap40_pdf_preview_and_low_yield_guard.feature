@planned @cap40 @feature_40_2 @sources_discovery
Feature: Full Source Content Preservation and Low-Yield PDF Guard
  As a NotebookBridge user reviewing and syncing PDF and cloud sources
  I want full extracted content preserved separately from the 280-character preview
  So that Source Preview and synced bundles never silently truncate documents

  Scenario: Preserve full extracted content separately from 280-character content_preview across all producers
    Given a multi-page PDF extracting 680 words of body text
    When candidate dicts are created via local scan, Discover, Connected Apps, Media, and Source Library producers
    Then every candidate dict built through build_candidate_dict contains full "content" separately from "content_preview"
    And len(content_preview) is at most 280 characters
    And Source Preview displays the full scrollable text with word and character counts
    And inline preview panes exceeding 4000 characters show a truncation indicator with an Open full preview link

  Scenario: Filter collect_documents against selected and removed candidate IDs
    Given extracted_documents contains three documents and one is deselected and another is removed
    When collect_documents prepares documents for Step 2 bundling
    Then only the currently selected non-removed candidate ID is returned

  Scenario: Trigger per-page OCR fallback and offer raw-PDF passthrough for low-yield PDFs
    Given an image-heavy PDF with a sparse header yielding fewer than 80 non-whitespace characters per page
    When PDFParser parses the document with OCR unavailable or still returning low yield
    Then extraction metadata attaches char_count, page_count, chars_per_page, and low_yield_warning
    And Source Preview displays the amber low-yield warning banner
    And toggling "Upload original PDF directly" persists raw_pdf_passthrough on the candidate

  Scenario: Preserve NotebookLM-parity structure across PDF tables, DOCX notes/lists, PPTX speaker notes, and XLSX comments
    Given representative PDF, DOCX, PPTX, and XLSX sources containing embedded tables, headers/footers, footnotes, hyperlinks, list markers, speaker notes, grouped shapes, cell comments, and uncalculated formulas
    When the corresponding parsers extract context into SourceDocument instances
    Then PDF and Office tables are preserved as Markdown tables
    And DOCX headers/footers, footnotes, hyperlinks, list markers, inline emphasis, and image captions are retained
    And PPTX speaker notes, grouped shape text, and chart labels are retained
    And XLSX cell comments are retained while uncalculated formulas and hidden sheets emit fidelity_warnings

  Scenario: Extract Podcasting 2.0 transcripts and preserve structured paragraphs and speaker labels in media transcripts
    Given a podcast RSS feed with a podcast:transcript tag and a YouTube or Vimeo caption track containing speaker labels and paragraphs
    When MediaTranscriptExtractor and MediaTranscriptionWaterfall extract the media context
    Then podcast:transcript is preferred over raw show notes and HTML show notes preserve paragraph structure
    And video captions retain paragraph breaks and speaker labels instead of collapsing into one line
    And fallback or auto-generated transcripts attach explicit transcription_tier and fidelity_warnings with a direct URL passthrough option

  Scenario: Validate cloud storage URLs and mark queued items as unresolved remote refs
    Given the user enters a blank or invalid URL scheme in the Cloud panel
    When the user clicks Queue cloud storage path
    Then inline field.error explains the invalid URL scheme
    And valid cloud URLs are queued as unresolved remote references rather than placeholder preview text
