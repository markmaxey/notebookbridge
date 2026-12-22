Feature: Capability 41 CLI End-to-End Parity and CLI-Only Journeys
  As a NotebookBridge CLI and automation operator
  I want all 11 overlapping GUI-CLI parity journeys and all CLI-only workflows verified end-to-end under cp1252
  So that headless scripts produce deterministic config.json, sync_ledger.json, and Markdown outputs without encoding crashes

  @cli_parity @cli_journey:ADD-H1
  Scenario: ADD-H1 consolidate to disk persists deterministic Markdown bundles under cp1252
    Given an isolated CLI workspace with valid source documents
    When the operator runs "consolidate --to-disk" for notebook "Parity Alpha"
    Then the CLI exits 0 with ASCII-only output and writes isolated Markdown bundles

  @cli_parity @cli_journey:ADD-H2
  Scenario: ADD-H2 consolidate to disk and Obsidian mirrors bundles to both targets
    Given an isolated CLI workspace with valid source documents
    When the operator runs "consolidate --to-disk --to-obsidian" for notebook "Multi Target"
    Then the CLI exits 0 with ASCII-only output and mirrors bundles to both disk and Obsidian vault

  @cli_parity @cli_journey:ADD-E2
  Scenario: ADD-E2 consolidate with Unicode and spaces produces deterministic bundle hashes
    Given an isolated CLI workspace with Unicode titles and path spaces
    When the operator runs "consolidate --to-disk" twice on the same inputs
    Then both runs exit 0 with ASCII-only output and produce identical Markdown SHA-256 hashes

  @cli_parity @cli_journey:LIB-H1
  Scenario: LIB-H1 library list filters seeded sources by query, type, and notebook
    Given a seeded Source Library and sync_ledger.json with two documents
    When the operator runs "library list --query alpha --type markdown --notebook parity_nb --json"
    Then the CLI exits 0 with ASCII-only JSON containing only the matching library document

  @cli_parity @cli_journey:LIB-H2
  Scenario: LIB-H2 library delete removes local source and vacuums unreferenced CAS blob
    Given a seeded Source Library and sync_ledger.json with two documents
    When the operator runs "library delete --source-id src-alpha"
    Then the CLI exits 0 with ASCII-only output and removes the deleted source from sync_ledger.json

  @cli_parity @cli_journey:CMP-H1
  Scenario: CMP-H1 consolidate compact new-notebook writes deduplicated Markdown
    Given an isolated CLI workspace with duplicate-paragraph sources
    When the operator runs "consolidate --compact --new-notebook Compacted_Out --to-disk"
    Then the CLI exits 0 with ASCII-only output and writes compacted Markdown containing deduplicated text

  @cli_parity @cli_journey:CMP-H2
  Scenario: CMP-H2 consolidate compact replace-in-place requires confirm and writes backup
    Given an isolated CLI workspace with duplicate-paragraph sources
    When the operator runs "consolidate --compact --replace-in-place" without and then with "--confirm"
    Then the unconfirmed run exits 1 and the confirmed run exits 0 while creating a backup

  @cli_parity @cli_journey:MRG-H1
  Scenario: MRG-H1 merge deduplicates two notebooks and exports to disk
    Given two isolated source notebook directories containing overlapping content
    When the operator runs "merge --source nb_a --source nb_b --dest Unified_Research --to-disk"
    Then the CLI exits 0 with ASCII-only output and writes merged Markdown bundles

  @cli_parity @cli_journey:MRG-E1
  Scenario: MRG-E1 merge enforces case-insensitive destination collision guard
    Given an existing destination notebook directory matching only case-insensitively
    When the operator runs "merge" without and then with "--allow-overwrite"
    Then the unconfirmed collision exits 1 and the overwrite run exits 0

  @cli_parity @cli_journey:SET-H1
  Scenario: SET-H1 setup zero-pii and show persist and redact config.json
    Given an isolated CLI config path
    When the operator runs "setup --zero-pii" and "setup --show"
    Then config.json persists validated directories and show masks primary_email safely

  @cli_parity @cli_journey:SET-H2
  Scenario: SET-H2 setup reset clears config.json while preserving state.json and notebooks
    Given an initialized config.json alongside existing state.json and notebook Markdown
    When the operator runs "setup --reset"
    Then config.json is reset while state.json and existing notebook files remain intact

  @cli_only
  Scenario: CLI-only recommend discovers related resources as JSON
    Given an isolated CLI workspace with a mocked recommendation engine
    When the operator runs "recommend --topic distributed --seed-url https://example.com/raft --json"
    Then the CLI exits 0 with ASCII-only JSON recommendations

  @cli_only
  Scenario: CLI-only extract-notebook writes local Markdown via exporter
    Given an isolated CLI workspace with a mocked local notebook exporter
    When the operator runs "extract-notebook --notebook Research --compact"
    Then the CLI exits 0 with ASCII-only extraction summary

  @cli_only
  Scenario: CLI-only backup archives notebook directory and mirrors to Obsidian
    Given an isolated CLI workspace with a source notebook directory
    When the operator runs "backup --notebook Archive_Test --to-obsidian"
    Then the CLI exits 0 with ASCII-only output and creates backup and Obsidian mirrors

  @cli_only
  Scenario: CLI-only watch install-schedule configures mocked OS scheduler
    Given a mocked background OS schedule manager
    When the operator runs "watch --install-schedule --schedule-frequency daily --notebook Daily_Sync"
    Then the CLI exits 0 with ASCII-only confirmation from the mocked scheduler

  @cli_only
  Scenario: CLI-only web-dashboard invokes server cleanly without opening browser
    Given a mocked FastAPI WebDashboard server entrypoint
    When the operator runs "web-dashboard --host 127.0.0.1 --port 8123 --no-browser"
    Then the CLI exits 0 and invokes serve_web_dashboard with the requested host and port

  @cli_only
  Scenario: CLI-only test-health validates disk space threshold
    Given an isolated temporary directory path
    When the operator runs "test-health --min-disk-gb 0.001"
    Then the CLI exits 0 with ASCII-only health check output

  @cli_only
  Scenario: CLI-only sync-state registers and reloads a state entry
    Given an isolated state.json path
    When the operator runs "sync-state --source-id doc-1 --content-hash abcdef" and inspects it
    Then both runs exit 0 with ASCII-only output and persist doc-1 in state.json

  @cli_only
  Scenario: CLI-only library prune removes selected source from notebook
    Given a seeded Source Library and sync_ledger.json with a notebook mapping
    When the operator runs "library prune --notebook parity_nb --source-id src-alpha"
    Then the CLI exits 0 with ASCII-only prune summary and updates sync_ledger.json

  @cli_only
  Scenario: CLI-only library reconcile vacuums orphaned blobs cleanly
    Given a seeded Source Library and sync_ledger.json
    When the operator runs "library reconcile --notebook parity_nb"
    Then the CLI exits 0 with ASCII-only reconcile summary

  @cli_only
  Scenario: CLI-only bug-report writes PII-scrubbed Markdown report
    Given an isolated output path for bug report generation
    When the operator runs "bug-report --error Token failure at /home/alice/secret.txt"
    Then the CLI exits 0 with ASCII-only output and writes a scrubbed Markdown report
