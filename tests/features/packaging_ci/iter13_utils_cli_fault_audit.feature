Feature: Iteration 13 utility, preset, metadata, and packaging fault audit
  As a NotebookBridge maintainer
  I want utility, preset, metadata, diagnostics, and packaging helpers to reject malformed inputs
  So that null-byte paths, UTF-8 BOM presets, non-dict configs, and whitespace paths fail safely

  Scenario: Cloud placeholder helpers handle embedded null-byte paths without raising ValueError
    Given a path containing an embedded null byte
    When cloud placeholder inspection, hydration, and scanning run on it
    Then inspection returns False, hydration returns unhydrated, and scans skip it

  Scenario: DiagnosticExporter handles a log path containing an embedded null byte
    Given a DiagnosticExporter and a log path containing an embedded null byte
    When export_bundle writes the diagnostic zip archive
    Then the archive contains system_info.json and the fallback errors.log message

  Scenario: PresetLibrary imports a JSON preset saved with a UTF-8 BOM
    Given a preset JSON file encoded with a UTF-8 byte order mark
    When PresetLibrary imports the preset file
    Then the preset is parsed, registered, and returned cleanly

  Scenario: PresetLibrary trims surrounding whitespace from preset names
    Given a fresh PresetLibrary
    When a preset is registered and imported with surrounding whitespace in its name
    Then the preset is stored and retrievable under the stripped name

  Scenario: PresetLibrary rejects non-dict preset configs with ValueError
    Given a fresh PresetLibrary
    When register_preset is called with None, a list, or a string config
    Then each call raises ValueError

  Scenario: PresetLibrary rejects empty or whitespace-only export paths
    Given a fresh PresetLibrary
    When export_preset_json is called with an empty or whitespace-only path
    Then each call raises ValueError without creating temp files

  Scenario: Metadata Windows-style path detection rejects non-ASCII drive letters
    Given a non-ASCII letter followed by a colon and backslash path
    When _is_windows_style_path inspects the path and extract_file_metadata runs
    Then the drive prefix alone is not treated as a Windows drive letter

  Scenario: generate_pyinstaller_spec skips writing when output_path is whitespace-only
    Given an empty temporary working directory
    When generate_pyinstaller_spec is called with a whitespace-only output_path
    Then it returns the spec content without creating any file in the directory
