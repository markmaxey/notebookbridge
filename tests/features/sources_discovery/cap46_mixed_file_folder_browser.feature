@cap46 @feature_46_1
Feature: Custom In-App Mixed Files & Folders Browser & Per-File Skip Reasons
  As a NotebookBridge desktop user adding local sources on Screen 1
  I want a single in-app browser that multi-selects files and folders together with live counts and plain-English skip reasons
  So that I can assemble mixed corpora in one pass and recover cleanly from unreadable or unsupported files

  Scenario: Multi-select mixed files and folders across navigation preserving selection
    Given the user opens the custom in-app mixed browser dialog from Screen 1 Browse
    And the user checks an individual Markdown file and a subfolder in the starting directory
    When the user navigates into a sibling directory and checks an additional PDF file
    And the user navigates back to the starting directory
    Then the previously checked file and subfolder remain selected
    And the two-tier bottom summary counter reflects all checked files and folders across both directories

  Scenario: Navigate via quick shortcuts, drive switcher, and editable path bar
    Given the custom in-app mixed browser dialog is open with quick shortcuts for Home, Desktop, Documents, and Downloads
    And a drive or root switcher displays the available Windows drive letters or POSIX root
    When the user activates a quick shortcut, switches roots, and submits a valid path in the editable path bar
    Then the directory listing updates to each target location without losing existing selections
    And submitting a nonexistent path shows a plain-English inline error without crashing or printing CLI hints

  Scenario: Filter entries by filename and toggle Show hidden files
    Given the current directory contains visible files, Unicode filenames, and hidden dotfiles
    When the dialog opens with Show hidden files disabled by default
    Then hidden entries are not displayed in the listing
    When the user types a case-insensitive substring in the filename filter
    Then only matching entries in the current directory remain visible without clearing prior selections
    When the user enables the Show hidden files toggle
    Then hidden dotfiles matching the active filter become visible

  Scenario: Compute asynchronous recursive folder count badge with 500+ cap and two-tier summary
    Given the user checks a large folder containing more than 500 supported files and nested subfolders
    When the background recursive counter completes without blocking the UI thread
    Then the checked folder displays an inline badge showing 500+ supported files
    And the two-tier bottom summary counter displays 500+ in the total files to import
    When the user unchecks the folder while another count is in flight
    Then the cancelled count result is discarded without overwriting the UI with stale numbers

  Scenario: Toggle Include subfolders and expand Preview included files list
    Given the user has checked a folder containing both root-level files and nested subfolder files
    When the user disables the Include subfolders toggle
    Then folder counts recompute asynchronously to exclude nested subfolder files
    When the user expands the Preview included files list inside the dialog
    Then the preview lists only the files matching the current Include subfolders setting

  Scenario: Surface plain-English per-file skip reasons in Screen 1 expandable amber warning banner without CLI hints
    Given a selected batch contains a valid Markdown sibling, an unreadable permission-denied PDF, a legacy .doc file, and a cloud-only OneDrive placeholder
    When Screen 1 finishes scanning the batch
    Then the valid Markdown sibling is added as an importable candidate
    And Screen 1 shows the expandable amber warning banner listing each skipped file beside its full plain-English reason
    And none of the banner text is truncated to 80 characters, contains a raw traceback, or prints CLI command hints such as notebookbridge auth

  Scenario: Handle unreadable folders, broken symlinks, and missing typed paths gracefully
    Given a workspace contains a permission-denied folder, a broken symlink, and a zero-byte file
    When the user navigates into the permission-denied folder or submits a missing typed path in the path bar
    Then the dialog shows a plain-English inline error without closing or losing existing selections
    When the user selects the directory containing the broken symlink and zero-byte file
    Then the scanner skips the broken symlink and zero-byte file with explicit plain-English reasons while keeping valid sibling files ready to import

  Scenario: Bound path bar and long labels inside dialog with visible entry list scrollbar
    Given the user opens the custom in-app mixed browser dialog from Screen 1 Browse
    When the user checks a folder with a very long nested file path and inspects the dialog controls
    Then the path bar and folder row expansion flags live on direct Row children to prevent overflow
    And long file, folder, and preview labels truncate with ellipsis on a single line
    And the entry list enables an always-visible scrollbar

  Scenario: Navigate backward and upward using Back and Up icon buttons
    Given the user opens the custom in-app mixed browser dialog from Screen 1 Browse
    Then the Back button is initially disabled and Back, Up, and Go buttons expose unique accessible labels
    When the user navigates into the nested subfolder and clicks Up then Back
    Then Up returns to the starting directory and Back returns to the nested subfolder
    And navigating to the filesystem root disables the Up button

  Scenario: Include OneDrive quick shortcut from environment variables or home fallback
    Given a synthetic home directory with and without OneDrive directories and environment variables
    When quick shortcuts are queried for each OneDrive configuration
    Then OneDrive appears alongside Home, Desktop, Documents, and Downloads only when a OneDrive directory exists

  Scenario: Navigate pasted quoted paths and handle resolve failures gracefully
    Given the user opens the custom in-app mixed browser dialog from Screen 1 Browse
    When the user navigates to a sibling directory wrapped in quotes with a trailing slash
    Then navigation succeeds and updates the current directory
    When Path.resolve raises OSError during manual navigation to a valid directory
    Then navigation still succeeds using the expanded path without crashing
    When Path.expanduser raises RuntimeError during navigation
    Then navigation handles it gracefully without an unhandled exception

  Scenario: Ignore __MACOSX and AppleDouble files and count nested subfolders accurately
    Given a folder containing nested subfolders, valid files, __MACOSX junk, and ._* AppleDouble files
    When counting the folder with show_hidden enabled and disabled
    Then __MACOSX and ._* entries are excluded from file counts, subfolder counts, and previews
    And subfolder_count reflects the real nested subfolders even when 500+ files sort before a subfolder
    And count_folder_sync never calls Path.exists on symlinks and IMAGE_EXTENSIONS are included in SUPPORTED_EXTENSIONS
    When scan_local_folder and scan_local_paths scan the same junk-mixed corpus
    Then __MACOSX and ._* entries are absent from candidates and skipped reasons

  Scenario: Confirming a folder in the mixed browser stages candidate files and deduplicates repeated selections
    Given a Screen 1 wizard with a folder containing valid Markdown files and a cloud-only placeholder
    When the user confirms the folder via the mixed browser callback
    Then the wizard stages the valid Markdown files and displays the skipped files banner
    When the user confirms the same folder and one of its Markdown files again
    Then the wizard candidate list contains no duplicate paths

  Scenario: Confirming a single PDF dispatches scanning onto a background task instead of blocking the UI thread
    Given a Screen 1 wizard with a slow PDF scan worker
    When the user confirms the PDF via the mixed browser callback
    Then the confirmation callback returns immediately before the scan worker completes
    When the background scan task finishes
    Then the PDF is staged in the wizard candidate list and the scan progress bar resets to idle

  Scenario: Include all supported image extensions consistently across browser counting, preview, and staging
    Given a folder containing Markdown, PDF, and supported image files in mixed case plus an unsupported .exe file
    When the mixed browser checks the folder and scans it for staging
    Then SUPPORTED_EXTENSIONS contains every extension from the shared IMAGE_EXTENSIONS constant
    And the folder count badge, preview list, and bottom summary include all six image files and exclude the .exe file
    And scan_local_folder stages all six image files alongside the Markdown and PDF siblings

  Scenario: Mixed browser counter excludes hostile filesystem artifacts while retaining valid control documents
    Given a hostile filesystem corpus directory
    When count_folder_sync counts the hostile filesystem corpus
    Then the mixed browser count excludes __MACOSX, AppleDouble files, and symlinks while keeping valid control files

  Scenario: Separate inner entry list scrollbar from outer dialog scrollbar with right-side clearance
    Given the user opens the custom in-app mixed browser dialog from Screen 1 Browse
    Then both the outer dialog column and the inner entry list keep scrolling enabled
    And the inner entry list container reserves explicit right-side margin clearance from the outer scrollbar track

  @issue:85
  Scenario: Disable and block selection of unsupported files in the mixed file browser
    Given a folder containing a supported Markdown file, an m4a audio file, and an unsupported executable file
    When the user opens the mixed browser in that folder and attempts to toggle the unsupported file
    Then the mixed browser disables the unsupported file checkbox and keeps it out of selected files while allowing the m4a and Markdown files

  @issue:85
  Scenario: Skip unsupported formats like m4a once without surfacing a red error banner
    Given a folder containing a Markdown file, an m4a audio file, and an unsupported binary file
    When load_candidate_sources_from_path scans the mixed folder
    Then the Markdown sibling is staged, the unsupported files are skipped once with plain-English reasons, and no error banner is raised

  @issue:85
  Scenario: Parse safe lossless document format aliases without error
    Given a folder containing safe alias files for Markdown, text, CSV, and XHTML
    When load_candidate_sources_from_path scans the alias folder
    Then every alias file is staged cleanly without triggering any error banner

  @issue:85
  Scenario: OS file picker and fallback scan worker filter out unsupported extensions
    Given a Screen 1 wizard without load_candidate_sources_from_path and a folder with supported and unsupported files
    When the user picks files and runs the fallback scan worker on the folder and an unsupported binary file
    Then pick_files constrains allowed_extensions to SUPPORTED_EXTENSIONS and the fallback scan skips unsupported files without staging binary content
