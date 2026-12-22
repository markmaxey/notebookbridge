@cap40 @feature_40_2 @sources_discovery
Feature: Candidate Contract, Media Transcripts, and Cloud URL Validation
  As a NotebookBridge user reviewing media, PDF, and cloud candidates
  I want full content preserved separately from 280-character previews, structured media transcripts, and validated cloud URLs
  So that candidate contracts stay lossless and explicit across all producers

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
