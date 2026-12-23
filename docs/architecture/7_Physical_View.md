# 7. Physical View

The Physical View maps the software components of the [src/notebookbridge/](../../src/notebookbridge/) system to physical hardware nodes, runtime execution processes, local file storage boundaries, external service endpoints, and network topologies.

## Table of Contents

- [1. System Deployment & Runtime Topology](#1-system-deployment--runtime-topology)
- [2. Infrastructure Node Specifications](#2-infrastructure-node-specifications)
- [3. Network & Security Ports Matrix](#3-network--security-ports-matrix)
- [4. Signed Windows MSI, macOS Notarization & CI Runner Topology (Cap 44) [Planned]](#4-signed-windows-msi-macos-notarization--ci-runner-topology-cap-44-planned)

## 1. System Deployment & Runtime Topology

The system operates as a local workstation/mobile client engine (Desktop GUI, Web mode, CLI, and embedded/remote `WebDashboard`) interacting with local storage and remote Web/IMAP/AI backends.

```mermaid
flowchart LR
    subgraph ClientHost ["Local Workstation / Execution Node (Windows, macOS, Linux)"]
        subgraph PythonRuntime ["Python 3.11+ / PyInstaller Runtime Environment"]
            CLI_PROC["notebookbridge CLI Process<br/>(cli/__init__.py)"]
            DOMAIN_SVC["Domain, STT & Compaction Engine<br/>(services/ + faster-whisper)"]
            JSON_REPO["AtomicJsonStateRepository"]
        end

        subgraph LocalFS ["Local Storage & File System (platformdirs)"]
            PLATFORM_DIRS["platformdirs Storage Layout<br/>(user_data_dir with legacy ~/.notebookbridge fallback)"]
            STATE_FILE["sync_ledger.json v2, ledger_audit.jsonl & config.json v2"]
            CAS_STORE[".library/blobs/<sha256> + .meta.json<br/>(Content-Addressed CAS Blobs)"]
            TMP_FILE["sync_ledger.json.tmp.uuid<br/>(Atomic Temporary Write File)"]
            INPUT_DOCS["Target-Agnostic Source Library (<workspace>/<user_folder>/*.md)<br/>Obsidian Vault, OS Cloud Mounts & Downloads"]
            PW_PROFILE["Isolated Browser Profiles<br/>(AppData/profiles/<provider> for NLM/GDrive/OneDrive/Dropbox)"]
            LOGS["errors.log, diagnostics.zip & sbom.spdx.json"]
        end

        subgraph HeadlessBrowser ["Playwright / Chromium Subprocess"]
            PLAYWRIGHT_PROC["Playwright Chromium / System Edge or Chrome<br/>([Planned Cap 39: BrowserRuntimeResolver + platformdirs cache])"]
        end

        subgraph DesktopUI ["Universal GUI & Live WebDashboard Subsystem"]
            TRAY_PROC["System Tray Daemon<br/>(pystray / TrayScheduler)"]
            FLET_UI["Flet 1.1.4 Standalone Desktop Window (flet-desktop)<br/>(5 Destinations / Material 3 / --web Fallback)"]
            WEB_DASH["WebDashboard ASGI Server<br/>(uvicorn + WS + /api/v1/jobs/ingest)"]
        end
    end

    subgraph NetworkBoundary ["Network Security Boundary"]
        ROBOTS_HTTP["HTTP/HTTPS Requests<br/>(robots.txt & Crawl Target Sites)"]
    end

    subgraph ExternalServices ["External AI & Cloud Services"]
        GOOGLE_NLM["Google NotebookLM Web App<br/>(notebooklm.google.com)"]
        ANYTHING_RAG["AnythingLLM / LocalRAG REST APIs"]
        IMAP_SERVERS["IMAP Email Gateways<br/>(imap.gmail.com / imap.aol.com)"]
        CLOUD_MIRROR["Cloud Storage & Webhook Targets<br/>(Drive / OneDrive / Dropbox / Webhooks)"]
    end

    CLI_PROC --> DOMAIN_SVC
    CLI_PROC --> FLET_UI
    CLI_PROC --> WEB_DASH
    DOMAIN_SVC --> JSON_REPO
    JSON_REPO -->|Atomic File Write & Rename| TMP_FILE
    TMP_FILE -->|Replace| STATE_FILE
    DOMAIN_SVC -->|CAS Blob Store| CAS_STORE
    DOMAIN_SVC -->|Read/Write Sources| INPUT_DOCS
    DOMAIN_SVC -->|Write Diagnostics| LOGS
    DOMAIN_SVC -->|Ethical Policy Check| ROBOTS_HTTP
    PLATFORM_DIRS --> LocalFS

    CLI_PROC -->|auth & Sync| PLAYWRIGHT_PROC
    PLAYWRIGHT_PROC -->|Persisted Session Cookies| PW_PROFILE
    PLAYWRIGHT_PROC -->|HTTPS Automation| GOOGLE_NLM
    DOMAIN_SVC -->|REST API| ANYTHING_RAG
    DOMAIN_SVC -->|TLS IMAPS 993| IMAP_SERVERS
    DOMAIN_SVC -->|HTTPS Sync / HMAC Webhook| CLOUD_MIRROR
    TRAY_PROC -->|Schedule Trigger| DOMAIN_SVC
    FLET_UI -->|LOCAL_ENGINE| DOMAIN_SVC
    FLET_UI -->|REMOTE_SERVER HTTP/WS| WEB_DASH
```

---

## 2. Infrastructure Node Specifications

| Node / Runtime | Platform / Binary Requirements | Network / I-O Protocols | Security & Privacy Boundaries | Status |
|---|---|---|---|---|
| **Python CLI & GUI Engine** | Python 3.11+ / [PyInstaller](https://pyinstaller.org) on Linux, macOS, Windows (`--onedir` planned in Cap 39.1 with bundled `docs/`) | Standard I/O, Local File System, [Flet](https://flet.dev) (`flet-desktop` `FLET_APP`), `platformdirs>=4.3.0` | Zero elevated privileges; PII scrubbed from logs/reports; `xvfb-run` + Windows `--desktop-smoke-timeout`; auto-created standard paths | Implemented (`3-OS CI smoke`; `--onedir` Planned Cap 39.1) |
| **State Repository & CAS Store** | Local File System (`sync_ledger.json` v2, `ledger_audit.jsonl`, `config.json` v2, and `.library/blobs/<sha256>`) | Atomic File Replacement (`replace`) with retry | Single-writer atomic replace; hashes/IDs/provenance only (no passwords); CAS body preservation | Implemented (Cap 33 & Cap 36 v2) |
| **Playwright Subprocess** | Headless/Headed Chromium (`[Playwright](https://playwright.dev) install chromium` to `platformdirs` cache or system Edge/Chrome `channel=` `[Planned Cap 39.1]`) | CDP / HTTPS | Per-provider isolated profiles (`profiles/notebooklm`, `gdrive`, `onedrive`, `dropbox`); stale `SingletonLock` cleanup | Implemented (`notebooklm`, Multi-Provider & Real DOM Cap 36–37) |
| **WebDashboard Server** | [FastAPI](https://fastapi.tiangolo.com) + Uvicorn ASGI (`127.0.0.1` default) | HTTP REST + WebSockets (`/ws/status`, `/ws/metrics`) | Localhost origin regex CORS; injectable `job_executor` | Implemented (`/api/v1/jobs/ingest`) |
| **Universal IMAP Adapter** | Python `imaplib` + SSL/TLS | Outbound IMAPS Port 993 | Read-only verification/attachment extraction | Implemented |
| **Tesseract OCR + Pillow** | Binary `tesseract` + `Pillow` (`PIL`) | Local subprocess stream (`SubprocessGuard`) | In-memory image preprocessing via [Tesseract](https://github.com/tesseract-ocr/tesseract) and [Pillow](https://python-pillow.org) (`PIL`) | Implemented |
| **Local STT Fallback** | Optional `faster-whisper` (`[stt]` extra) | Local CPU/int8 inference | `$0.00` offline transcription; no audio sent to paid APIs | Implemented |

---

## 3. Network & Security Ports Matrix

```mermaid
flowchart TD
    subgraph LocalMachine ["Host Workstation (Local Machine)"]
        CLIENT_ENGINE["notebookbridge Engine & Flet GUI"]
        LOCAL_WEB["Localhost WebDashboard / Web Clipper<br/>(127.0.0.1 ephemeral or configured port)"]
    end

    subgraph ExternalNetwork ["External Network Endpoints"]
        HTTP_WEB["HTTP (80) / HTTPS (443)<br/>Crawl Targets & Google NotebookLM"]
        IMAP_TLS["IMAPS (993)<br/>TLS Email Retrieval"]
        REST_TARGETS["HTTP/HTTPS<br/>AnythingLLM / LocalRAG / Webhooks"]
    end

    CLIENT_ENGINE -->|Localhost IPC / HTTP| LOCAL_WEB
    CLIENT_ENGINE -->|Outbound 80/443| HTTP_WEB
    CLIENT_ENGINE -->|Outbound 993| IMAP_TLS
    CLIENT_ENGINE -->|Outbound REST| REST_TARGETS
```

- **Local Listeners:** `WebDashboard` and `WebClipperEndpoint` bind to `127.0.0.1` by default (never exposing unauthenticated wildcard interfaces unless explicitly configured).
- **Outbound Connections:** Client-initiated outbound HTTP/HTTPS (crawling, Playwright NotebookLM, REST targets, webhooks) and IMAPS (Port 993).
- **Supply Chain Integrity:** Full transitive Python dependency inventory exported to `sbom.spdx.json` from [uv.lock](../../uv.lock), strictly excluding external SaaS endpoints.

---

## 4. Signed Windows MSI, macOS Notarization & CI Runner Topology (Cap 44) [Planned]

In Capability `44` (`[Planned]`), [GitHub Actions](https://github.com/features/actions) release and nightly workflows decouple capacity-starved `macos-latest` (`arm64`) runners from the reliable `macos-15-intel` primary runner, compile per-user Windows `.msi` packages with WiX `MajorUpgrade`, and gate Authenticode (`SignPath.io` + `signtool verify /pa`) and Apple `notarytool` + `stapler` behind configured release secrets:

```mermaid
flowchart LR
    subgraph ReleaseCI ["GitHub Actions Release Pipeline [Planned Cap 44]"]
        WIN_BUILD["windows-latest<br/>PyInstaller + WiX per-user .msi<br/>(MajorUpgrade + shortcuts)"]
        WIN_SIGN["SignPath.io Foundation +<br/>signtool verify /pa<br/>(when secrets active)"]
        MAC_INTEL["macos-15-intel (Primary)<br/>PyInstaller + codesign"]
        MAC_NOTARY["xcrun notarytool submit --wait<br/>+ stapler staple (optional secrets)"]
        MAC_ARM["macos-latest arm64<br/>(Isolated best-effort job)"]
        GH_REL["GitHub Releases<br/>(.msi, archives, SHA-256 checksums)"]
    end

    WIN_BUILD --> WIN_SIGN
    WIN_SIGN --> GH_REL
    MAC_INTEL --> MAC_NOTARY
    MAC_NOTARY --> GH_REL
    MAC_ARM -.->|Best-effort optional artifact| GH_REL
```
