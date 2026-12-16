Feature: 25.3 Sources, Discovery, Media & Recommender GUI Workspace

  Scenario: Scanning real local files (TXT, HTML, PDF, DOCX, XLSX, PPTX, OCR image) into candidate checklist
    Given a temporary folder containing real TXT, HTML, PDF, DOCX, XLSX, PPTX, and PNG image files
    When the user scans that folder from the "Import, Process & Export" workspace
    Then CompositeDocumentParser and OCREngineAdapter should extract real text and metadata into the candidate checklist

  Scenario: Crawling web URLs dynamically and recursively while enforcing robots.txt ethical policy
    Given a local HTTP fixture server serving robots.txt and linked HTML pages
    When the user runs dynamic and recursive web crawling from the "Import, Process & Export" workspace
    Then EthicalCrawlingPolicy should skip disallowed paths and RecursiveUrlCrawler should add allowed pages to candidate sources

  Scenario: Ingesting sources from IMAP email attachments and cloud storage URLs
    Given a mock IMAP mailbox adapter with attachments and a local HTTP cloud storage fixture
    When the user triggers IMAP attachment ingestion and CloudStorageFactory URL ingestion in "Import, Process & Export"
    Then extracted email documents, attachments, and cloud documents should appear in the candidate checklist

  Scenario: Expanding media playlists (YouTube, Vimeo, Apple Podcasts) and triggering STT fallback
    Given deterministic local media feed fixtures with captions and an audio-only episode lacking native captions
    When the user expands the playlist with item selection rules and enables Audio STT fallback in "Import, Process & Export"
    Then MediaTranscriptExtractor should expand selected episodes and AudioSTTFallbackPipeline should produce a fallback transcript

  Scenario: Running contextual resource recommender and toggling discovered candidate checklist items
    Given existing source documents and a local web discovery search endpoint
    When the user enters a topic description and clicks "Discover Resources" in "Import, Process & Export"
    Then ResourceRecommendationEngine should populate ranked candidate items that can be filtered, toggled, and previewed
