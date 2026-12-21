Feature: Iteration 11 GUI modules and dashboard bug-hunt hardening
  Verify targeted security, atomicity, parsing, and validation fixes across
  diagnostics, bookmark_wizard, state, dashboard, and wizard modules.

  Scenario: Diagnostics export rejects path traversal in timestamp parameter
    Given a temporary diagnostics destination directory
    When I export diagnostics with timestamp "../../evil"
    Then a ValidationError is raised for the diagnostic export

  Scenario: Diagnostics export rejects subdirectory slash in timestamp parameter
    Given a temporary diagnostics destination directory
    When I export diagnostics with timestamp "sub/dir"
    Then a ValidationError is raised for the diagnostic export

  Scenario: Bookmark JSON parser returns empty list for deeply nested JSON
    Given deeply nested bookmark JSON exceeding Python recursion depth
    When I parse the JSON bookmarks
    Then the parsed bookmark list is empty

  Scenario: Bookmark JSON file loader supports UTF-8 BOM and strips URL whitespace
    Given a UTF-8 BOM JSON bookmark file containing a whitespace-padded URL
    When I load the bookmarks via import_bookmarks_file and load_bookmark_checklist
    Then both loaders return the stripped bookmark URL

  Scenario: sync_state_dir preserves previous state when target state.json is corrupt
    Given a GuiWorkspaceState pointing to a valid initial state directory
    And a second state directory containing a corrupt state.json file
    When I call sync_state_dir on the corrupt directory
    Then StateError is raised and the original state_dir and ingestion_state are preserved

  Scenario: Dashboard treats whitespace-padded pending remote ID as unsynced
    Given a SourceInspectorDashboard with an entry whose notebooklm_id is "  pending  "
    When I inspect dashboard statistics and source view models
    Then the entry is reported as pending and not synced

  Scenario: Setup wizard rejects writable regular file as state storage directory
    Given a SetupWizardController on the STATE_STORAGE step
    And a writable regular file is configured as state_dir
    When I validate the current wizard step
    Then validation fails because the path is not a directory
