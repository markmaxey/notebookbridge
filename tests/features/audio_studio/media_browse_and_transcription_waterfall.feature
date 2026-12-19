Feature: Zero-Key Media Browse, Playlist Expansion & Google-Preferred Transcription Waterfall
  As a researcher ingesting YouTube, Vimeo, and Podcast content
  I want zero-API-key media search, 1-source-per-video playlist expansion, and a transparent Google-preferred transcription waterfall
  So that every media item combines Description and Transcript cleanly with clear fallback notices when Google sign-in is skipped

  Scenario: Search public YouTube, Vimeo, and Podcast feeds without API keys and expand playlists per video
    Given a user on the YouTube & Podcasts panel without any paid API keys configured
    When the user searches by keyword or pastes a multi-video playlist or podcast RSS feed URL
    Then matching public results render in a selectable checklist without requiring API keys
    And expanding a playlist stages 1 discrete Staged Source per selected video or episode

  Scenario: Unify media description and transcript via Google-preferred waterfall with explicit JIT fallback notice
    Given a captionless media item where the user skips JIT Google sign-in
    When the Transcription Waterfall resolves via local faster-whisper or finds the stt extra absent
    Then the resulting SourceDocument unifies "## Description" and "## Transcript" sections with the active tier recorded
    And the UI displays an explicit JIT Fallback Notice explaining accuracy trade-offs or actionable recovery when stt is missing
