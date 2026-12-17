Feature: 32.3 Minimal config.json, Just-In-Time Setup, Warnings, Tooltips, and Bookmark Checklist
  As a non-technical NotebookBridge user
  I want minimal first-run setup without mandatory email, clear warnings, plain-English tooltips, and a folder-grouped bookmark checklist
  So that I can start using NotebookBridge immediately without upfront friction or accidental data loss

  Scenario: Step through minimal config.json setup without mandatory email and blank default Profile Name
    Given no completed config.json file exists on startup
    When the user steps through Setup & Preferences one step at a time
    Then Profile Name defaults blank for anonymous local use, Primary Email is omitted from required setup, writable folder defaults and default export target are saved, and config.json records setup completion

  Scenario: Warn user about impact before completing or leaving setup prematurely
    Given required storage paths in Setup & Preferences are missing or invalid
    When the user clicks Complete Setup or tries to navigate away before finishing setup
    Then a confirmation warning explains the exact functional impact before allowing the user to proceed

  Scenario: Prompt specialized settings Just-In-Time and support non-destructive Delete and Recreate Setup
    Given minimal config.json setup is complete without IMAP, Obsidian vault, or AnythingLLM credentials
    When the user chooses those specialized sources or targets in UC-1 or triggers Delete and Recreate Setup in Settings & Tools
    Then specialized fields prompt Just-In-Time in context, and Delete and Recreate Setup resets config.json while preserving state.json and notebooks/ on disk

  Scenario: Import browser bookmarks with Select All, Deselect All, and per-item checklist preview
    Given a Netscape HTML or Chrome JSON bookmark export containing multiple folders and links
    When the bookmark file is loaded in the bookmark checklist
    Then the user can toggle Select All, Deselect All, entire folders, and individual bookmark items before staging them into Step 1 Import

  Scenario: Display plain-English labels, tooltips, and clickable help guidance without legacy Team Vault controls
    Given Setup & Preferences renders for a new user
    When inspecting form labels, help icons, and secondary sections
    Then controls display plain-English labels with "?" tooltip guidance and legacy Team Vault, RBAC, and Preset Sharing controls are absent
