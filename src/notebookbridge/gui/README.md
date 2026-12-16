# Universal GUI & WebDashboard (`gui/`)

Unified [Flet](https://flet.dev) cross-platform GUI (3 Use-Case + Settings views), [FastAPI](https://fastapi.tiangolo.com) `WebDashboard`, `PipelineCoordinator`, and `HelpLinker`.

```mermaid
flowchart LR
    App["universal_app.py"] --> State["state.py (GuiWorkspaceState)"]
    App --> Views["views/README.md (4 UseCaseDestinations)"]
    App --> Pipe["pipeline.py (LOCAL_ENGINE / REMOTE_SERVER)"]
    Pipe --> Web["web_dashboard.py"]
    App --> Help["help_linker.py (USER_GUIDE.md / USE_CASES_GUI.md)"]
```

## Subdirectories

| Subdirectory | Description |
| :--- | :--- |
| [views/README.md](views/README.md) | Builders for the 3 primary `UseCaseDestination` views and `Settings & Tools` |
| [workspaces/README.md](workspaces/README.md) | Legacy builders for the 6 `WorkspaceName` UI workspaces |

## Modules

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | GUI package marker |
| [bookmark_wizard.py](bookmark_wizard.py) | Browser bookmark HTML importer and visual selector |
| [config.py](config.py) | `AppConfig` and atomic `AppConfigStore` for minimal `config.json` persistence |
| [dashboard.py](dashboard.py) | `SourceInspectorDashboard` word/token analytics and sync history |
| [desktop_installer.py](desktop_installer.py) | OS desktop installer and shortcut generator |
| [diagnostics.py](diagnostics.py) | GUI diagnostics controller wrapper |
| [help_linker.py](help_linker.py) | Section extractor mapping `HelpTopic` enums to [USE_CASES_GUI.md](../../../docs/USE_CASES_GUI.md) and [USER_GUIDE.md](../../../docs/USER_GUIDE.md) |
| [pipeline.py](pipeline.py) | Background `PipelineCoordinator` supporting `LOCAL_ENGINE` and `REMOTE_SERVER` |
| [state.py](state.py) | Shared `GuiWorkspaceState`, `WorkspaceName`, and `FriendlyErrorTranslator` |
| [targets.py](targets.py) | `ObsidianTargetProvider` and `build_target_provider` factory |
| [universal_app.py](universal_app.py) | Main `NotebookBridgeUniversalApp` [Flet](https://flet.dev) shell (`notebookbridge-gui`) |
| [web_dashboard.py](web_dashboard.py) | [FastAPI](https://fastapi.tiangolo.com) `WebDashboard` REST + WebSocket live monitoring server |
| [wizard.py](wizard.py) | Guided setup wizard and zero-PII config generator |
