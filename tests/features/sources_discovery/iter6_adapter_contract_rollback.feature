Feature: Iteration 6 WS-3 Adapter Contract Conformance and Partial-Failure Rollback
  As a NotebookBridge maintainer
  I want all infrastructure adapters and target services to satisfy their contracts, handle malformed inputs safely, remain idempotent, and roll back partial failures
  So that interrupted operations never leak resources or leave corrupted state

  Scenario: All target providers conform to the TargetProvider protocol
    Given instantiated NotebookLM, AnythingLLM, and LocalRAG target providers
    When I verify runtime protocol conformance and empty list responses
    Then every provider satisfies the TargetProvider protocol and returns expected types

  Scenario: PlaywrightNotebookLMGateway conforms to gateway protocols
    Given a PlaywrightNotebookLMGateway instance with a stub page factory
    When I check runtime protocol conformance
    Then it satisfies both NotebookLMGateway and SummarizationGatewayProtocol

  Scenario: TargetProviderRegistry registers retrieves and auto-creates notebooks
    Given a TargetProviderRegistry with a fake TargetProvider
    When I invoke auto_create_and_upload for the registered target
    Then the registry returns the notebook ID and document ID and raises KeyError for unknown targets

  Scenario: TargetPullService rolls back created and overwritten files when write_source fails mid-batch
    Given a workspace with an existing source and a pull batch of three documents where item two fails to write
    When execute_pull encounters a write error on the second document
    Then the newly created file is removed and the overwritten file retains its original content

  Scenario: TargetPullService rolls back files when ledger commit fails after all writes
    Given a workspace with an existing source and a pull batch where ledger commit fails
    When execute_pull fails during commit_export_mapping
    Then the newly created file is removed and the overwritten file retains its original content

  Scenario: PlaywrightNotebookLMGateway cleans up Playwright runtime when context launch fails
    Given a PlaywrightNotebookLMGateway whose persistent context launch raises an error
    When _get_page is called without a page factory
    Then the started Playwright runtime is stopped and gateway state is reset

  Scenario: PlaywrightNotebookLMGateway removes orphaned audio when transcript write fails
    Given a PlaywrightNotebookLMGateway downloading a new audio overview artifact
    When writing the transcript JSON fails after writing the audio file
    Then the newly created audio file is removed

  Scenario: PlaywrightNotebookLMGateway restores prior audio bytes when transcript write fails on overwrite
    Given a target directory with an existing audio file for an artifact
    When download_audio_and_transcript fails while writing the transcript JSON
    Then the existing audio file is restored to its previous bytes

  Scenario: WebClipperEndpoint rolls back socket and running flag when thread start fails
    Given a WebClipperEndpoint whose background thread fails to start
    When start is called on the endpoint
    Then the server socket is closed and is_running returns False

  Scenario: WebClipperEndpoint closes socket and resets state even when shutdown fails
    Given a started WebClipperEndpoint whose server shutdown raises an error
    When stop is called on the endpoint
    Then the server socket is still closed and is_running returns False

  Scenario: Target providers prune stale last_pull_metadata when framed bundle uncompaction fails
    Given a NotebookLMTargetProvider receiving a corrupt framed bundle source
    When pull_sources runs on the provider
    Then warnings record the corruption and last_pull_metadata contains no orphan member IDs

  Scenario: AnythingLLMProvider and LocalRAGProvider prune stale last_pull_metadata on corrupt bundle
    Given AnythingLLM and LocalRAG providers receiving a corrupt framed bundle source
    When pull_sources runs on both providers
    Then neither provider retains orphan member IDs in last_pull_metadata

  Scenario: OCREngineAdapter produces deterministic doc_id for identical image bytes and paths
    Given an OCREngineAdapter with stubbed Tesseract extraction
    When extract_to_source_document is called twice with identical bytes and identical path
    Then the generated doc_id values match deterministically across calls

  Scenario: OSSchedulerAdapter Linux crontab install is idempotent across repeated calls
    Given an OSSchedulerAdapter configured for Linux crontab with a recording subprocess guard
    When install_schedule is called twice with daily frequency
    Then the resulting crontab contains exactly one NotebookBridge schedule block

  Scenario: WebClipperEndpoint clipping is idempotent for identical repeated URLs
    Given a WebClipperEndpoint with an in-memory IngestionState
    When the same URL and content are clipped twice
    Then both responses return the same source_id and content_hash

  Scenario: TrayScheduler lifecycle transitions are idempotent and clean
    Given a TrayScheduler with a no-op callback
    When start pause resume and stop are called repeatedly
    Then each transition leaves the scheduler in the expected consistent state

  Scenario: IMAPEmailAdapter extracts attachments with capitalized Content-Disposition header
    Given a raw MIME message with Content-Disposition set to uppercase ATTACHMENT and no filename
    When parse_raw_mime parses the message
    Then the part is extracted as an attachment rather than dropped

  Scenario: GmailAttachmentScraper returns empty list for zero and negative limits
    Given a GmailAttachmentScraper with three mocked IMAP message IDs
    When fetch_attachments is called with limit 0 and limit -1
    Then both calls return an empty list without fetching messages

  Scenario: GmailAttachmentScraper passes configured timeout to IMAP4_SSL
    Given a GmailAttachmentScraper configured with a custom timeout
    When connect establishes a new IMAP4_SSL connection
    Then IMAP4_SSL is invoked with that timeout

  Scenario: AnythingLLMProvider and LocalRAGProvider handle malformed null JSON fields safely
    Given AnythingLLM and LocalRAG HTTP transports returning JSON payloads with null and wrong-typed fields
    When ensure_notebook_exists upload_document list_notebooks and list_sources are called
    Then the providers return safe fallback values without raising AttributeError or TypeError
