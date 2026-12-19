Feature: 37.1 Easy Unified Connections and Auth
  As a non-technical NotebookBridge user
  I want 1-click sign-in, automatic OS cloud folder detection, and inline sign-in cards
  So that I can connect Google Drive, Dropbox, OneDrive, NotebookLM, Obsidian, AnythingLLM, and IMAP without developer API keys

  Scenario: Authenticate providers inline or via Settings Connections without developer API setup
    Given an AuthSessionManager with OS-isolated profile storage and local cloud folder detection
    When the user inspects Settings Connections or triggers an unauthenticated cloud or NotebookLM action
    Then OS-mounted Google Drive, OneDrive, or Dropbox folders are detected automatically
    And unauthenticated browser providers show an inline "Sign in to <Provider> to continue" prompt launching headed login
    And closing the browser login window releases SingletonLock cleanly and preserves staged items with status "cancelled"

  Scenario: Test IMAP connection presets and provider disconnection without storing passwords
    Given an AuthSessionManager configured with IMAP and browser providers
    When testing IMAP connection presets and disconnecting authenticated providers
    Then IMAP verifies connection without saving plaintext passwords to configuration
    And provider disconnection clears active session artifacts and resets status
