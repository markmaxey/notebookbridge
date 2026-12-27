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
