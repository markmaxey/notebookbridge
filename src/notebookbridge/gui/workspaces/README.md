# GUI Workspace Builders (`gui/workspaces/`)

Modular [Flet](https://flet.dev) workspace UI builders organized strictly by the six `WorkspaceName` affinities.

## Files

| File | Affinity Workspace |
| :--- | :--- |
| [__init__.py](__init__.py) | Workspace builder exports |
| [_base.py](_base.py) | Shared `BaseWorkspace` layout helpers and error-banner synchronization |
| [setup_presets.py](setup_presets.py) | `1. Setup & Presets` — Wizard, bookmarks, presets, vault, and multi-account auth |
| [sources_discovery.py](sources_discovery.py) | `2. Sources & Discovery` — Source checklist, media URLs, and recommender |
| [process_targets.py](process_targets.py) | `3. Process & Targets` — Consolidation, compaction, pruning, and target selection |
| [audio_studio.py](audio_studio.py) | `4. Audio Studio` — Audio overview generation, downloads, and citation lineage |
| [monitor_extract.py](monitor_extract.py) | `5. Monitor & Extract` — Live progress monitor, tray, and local extraction |
| [state_diagnostics.py](state_diagnostics.py) | `6. State, Settings & Diagnostics` — State inspector, config overrides, and diagnostics |
