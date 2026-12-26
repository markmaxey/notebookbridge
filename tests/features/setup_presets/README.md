# Gherkin Features: `setup_presets`

First-run setup wizard, HelpLinker, storage configuration, bookmarks, presets, and universal GUI shell.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["setup_presets"]
    Dom --> F0["bookmark_wizard.feature"]
    Dom --> F1["config_overrides_manager.feature"]
    Dom --> F2["gui_6workspace_web_dashboard.feature"]
    Dom --> F3["gui_help_linker.feature"]
    Dom --> F4["gui_setup_presets_vault.feature"]
    Dom --> F5["gui_state_pipeline.feature"]
    Dom --> F6["gui_storage_config.feature"]
    Dom --> F7["gui_wizard.feature"]
    Dom --> F8["universal_cross_platform_gui.feature"]
    Dom --> F9["use_case_gui_shell_layout.feature"]
    Dom --> F10["jit_setup_wizard_and_bookmarks.feature"]
    Dom --> F11["jit_destination_creation.feature"]
    Dom --> F12["gui_streamlining_and_rebrand.feature"]
    Dom --> F13["zero_blocker_jit_defaults.feature"]
    Dom --> F14["gui_theme_and_navigation.feature"]
    Dom --> F15["gui_ergonomics_and_copy.feature"]
    Dom --> F16["unified_connections_auth.feature"]
    Dom --> F17["cap46_browse_local_library_resync.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [bookmark_wizard.feature](bookmark_wizard.feature) | Layer 11.4 Visual Bookmark Importer & Setup Wizard | 3 | Capability 11 (11.4), Capability 11 (11.4) | [test_bookmark_wizard.py](../../step_defs/setup_presets/test_bookmark_wizard.py) |
| [config_overrides_manager.feature](config_overrides_manager.feature) | 24.3 Universal Configuration Manager & Default Overrides Editor | 2 | Capability 24 (24.3), Capability 24 (24.3) | [test_config_overrides_manager.py](../../step_defs/setup_presets/test_config_overrides_manager.py) |
| [gui_6workspace_web_dashboard.feature](gui_6workspace_web_dashboard.feature) | 25.1 Universal GUI 6-Workspace Shell and Live WebDashboard UI | 5 | Capability 25 (25.1), Capability 25 (25.1) | [test_gui_6workspace_web_dashboard.py](../../step_defs/setup_presets/test_gui_6workspace_web_dashboard.py) |
| [gui_help_linker.feature](gui_help_linker.feature) | GUI Documentation & Help Linker | 3 | Capability 2 (2.4), Capability 2 (2.4) | [test_gui_help_linker.py](../../step_defs/setup_presets/test_gui_help_linker.py) |
| [gui_setup_presets_vault.feature](gui_setup_presets_vault.feature) | 25.2 Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace | 5 | Capability 25 (25.2), Capability 25 (25.2) | [test_gui_setup_presets_vault.py](../../step_defs/setup_presets/test_gui_setup_presets_vault.py) |
| [gui_state_pipeline.feature](gui_state_pipeline.feature) | 25.1a Shared GUI State, Error Translation, PipelineCoordinator, and 6-Workspace Builders | 9 | Capability 25 (25.1a) | [test_gui_state_pipeline.py](../../step_defs/setup_presets/test_gui_state_pipeline.py) |
| [gui_storage_config.feature](gui_storage_config.feature) | Desktop GUI Configurable Storage Workspace | 3 | Capability 15 (15.1), Capability 15 (15.1) | [test_gui_storage_config.py](../../step_defs/setup_presets/test_gui_storage_config.py) |
| [gui_wizard.feature](gui_wizard.feature) | Desktop GUI First-Run Setup Wizard | 3 | Capability 2 (2.3), Capability 2 (2.3) | [test_gui_wizard.py](../../step_defs/setup_presets/test_gui_wizard.py) |
| [universal_cross_platform_gui.feature](universal_cross_platform_gui.feature) | 24.1 [Flet](https://flet.dev) Universal Cross-Platform App & Adaptive Navigation Shell | 13 | Capability 24 (24.1), Capability 24 (24.1) | [test_universal_cross_platform_gui.py](../../step_defs/setup_presets/test_universal_cross_platform_gui.py) |
| [use_case_gui_shell_layout.feature](use_case_gui_shell_layout.feature) | 32.2 Use-Case Sidebar, Per-Notebook Disk Isolation, Unified Status Bar, and Settings Menu | 3 | Capability 32 (32.2) — Implemented | `Implemented` |
| [jit_setup_wizard_and_bookmarks.feature](jit_setup_wizard_and_bookmarks.feature) | 32.3 Minimal config.json, Just-In-Time Setup, Warnings, Tooltips, and Bookmark Checklist | 5 | Capability 32 (32.3) — Implemented | `Implemented` |
| [jit_destination_creation.feature](jit_destination_creation.feature) | Just-In-Time Destination Selection and Inline Creation | 1 | Capability 33 (33.4) — Completed | [test_jit_destination_creation.py](../../step_defs/setup_presets/test_jit_destination_creation.py) |
| [gui_streamlining_and_rebrand.feature](gui_streamlining_and_rebrand.feature) | GUI Workflow Rebrand and Legacy Surface Removal | 2 | Capability 34 (34.1) — Completed | [test_gui_streamlining_and_rebrand.py](../../step_defs/setup_presets/test_gui_streamlining_and_rebrand.py) |
| [zero_blocker_jit_defaults.feature](zero_blocker_jit_defaults.feature) | Zero-Blocker Default Directories and True JIT Prompts | 2 | Capability 34 (34.2) — Completed | [test_zero_blocker_jit_defaults.py](../../step_defs/setup_presets/test_zero_blocker_jit_defaults.py) |
| [gui_theme_and_navigation.feature](gui_theme_and_navigation.feature) | Material 3 Theme Parity, Visual Hierarchy, and 5-Destination Navigation | 2 | Capability 35 (35.1) — Completed | [test_gui_theme_and_navigation.py](../../step_defs/setup_presets/test_gui_theme_and_navigation.py) |
| [gui_ergonomics_and_copy.feature](gui_ergonomics_and_copy.feature) | Form Ergonomics, Keyboard Submit, Plain-Language Copy, and Safeguards | 2 | Capability 35 (35.2) — Completed | [test_gui_ergonomics_and_copy.py](../../step_defs/setup_presets/test_gui_ergonomics_and_copy.py) |
| [unified_connections_auth.feature](unified_connections_auth.feature) | 37.1 Easy Unified Connections and Auth | 1 | Capability 37 (37.1) — Implemented | [test_unified_connections_auth.py](../../step_defs/setup_presets/test_unified_connections_auth.py) |
| [cap46_browse_local_library_resync.feature](cap46_browse_local_library_resync.feature) | Browse Local Library Re-Sync Mode and Metadata Filter Chips | 6 | Capability 46 (46.2) — Planned | *Planned (Stage D)* |
