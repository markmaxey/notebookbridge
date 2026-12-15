# Infrastructure Adapters (`adapters/`)

Implements domain gateway and repository protocols for browser automation, multi-target backends, email/cloud sources, atomic JSON persistence, OCR, scheduling, and web endpoints.

```mermaid
flowchart LR
    Target["target_provider.py"] --> NLM["Google NotebookLM / AnythingLLM / LocalRAG"]
    PW["playwright_gateway.py"] --> Browser["Playwright Chromium"]
    State["atomic_json_state.py"] --> Disk["Atomic state.json"]
    Web["web/README.md"] --> FastAPI["FastAPI Metrics & WebSockets"]
```

## Subdirectories

| Subdirectory | Description |
| :--- | :--- |
| [web/README.md](web/README.md) | [FastAPI](https://fastapi.tiangolo.com) web sub-package hosting WebSocket and metrics routers |

## Modules

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Adapters subpackage exports |
| [atomic_json_state.py](atomic_json_state.py) | Crash-safe atomic temp-write + `replace()` JSON `StateRepository` |
| [cloud_storage.py](cloud_storage.py) | [Google Drive](https://drive.google.com), [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage), and [Dropbox](https://www.dropbox.com) scrapers |
| [cloud_sync.py](cloud_sync.py) | Cloud archive mirror sync and multi-account profile switcher |
| [dynamic_scraper.py](dynamic_scraper.py) | JavaScript-enabled dynamic web scraper honoring crawl policies |
| [gmail_scraper.py](gmail_scraper.py) | Gmail sent-mail and attachment scraper |
| [imap_adapter.py](imap_adapter.py) | Universal IMAP email adapter and gated confirmation link handler |
| [json_state.py](json_state.py) | Baseline JSON state repository implementation |
| [ocr_engine.py](ocr_engine.py) | [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR adapter with [Pillow](https://python-pillow.org) image preprocessing |
| [os_scheduler.py](os_scheduler.py) | Cross-platform OS background scheduling adapter (`crontab`, `launchd`, `schtasks`) |
| [playwright_gateway.py](playwright_gateway.py) | [Playwright](https://playwright.dev) [Google NotebookLM](https://notebooklm.google.com) gateway with fallback selector chains and native media passthrough |
| [target_provider.py](target_provider.py) | `TargetProvider` implementations (`NotebookLMTargetProvider`, [AnythingLLM](https://anythingllm.com), `LocalRAGProvider`) |
| [tray_scheduler.py](tray_scheduler.py) | System tray adapter and background sync scheduler |
| [web_clipper.py](web_clipper.py) | Lightweight HTTP web clipper endpoint |
| [webhook_relay.py](webhook_relay.py) | HMAC-signed multi-target webhook relay hub |
