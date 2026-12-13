# 7. Physical View

The Physical View maps the software components of the `notebooklm` system to physical hardware nodes, runtime execution processes, local file storage boundaries, external service endpoints, and network topologies.

## 1. System Deployment & Runtime Topology

The system operates primarily as a local client workstation engine interacting with file storage and remote Web/IMAP interfaces.

```mermaid
flowchart LR
    subgraph ClientHost ["Local Workstation / Execution Node"]
        subgraph PythonRuntime ["Python 3.11+ Runtime Environment"]
            CLI_PROC["notebooklm CLI Process<br/>(cli.py dispatcher)"]
            DOMAIN_SVC["Domain & Services Engine<br/>(validation, consolidation, policy)"]
            JSON_REPO["JsonStateRepository Adapter"]
        end

        subgraph LocalFS ["Local Storage & File System"]
            STATE_FILE["state.json<br/>(Ingestion State Database)"]
            TMP_FILE["state.json.tmp.uuid<br/>(Atomic Temporary Write File)"]
            INPUT_DOCS["input_sources.json / Markdown Vault"]
            LOGS["errors.log / Diagnostic Bundles"]
        end

        subgraph HeadlessBrowser ["Headless Execution Subsystem [Planned]"]
            PLAYWRIGHT_PROC["Playwright / Chromium Subprocess<br/>[Planned]"]
        end

        subgraph DesktopUI["Universal GUI & Live WebDashboard Subsystem [Cap 24/25]"]
            TRAY_PROC["System Tray Daemon<br/>(pystray / TrayScheduler)"]
            FLET_UI["Flet 1.1.4 6-Workspace GUI<br/>(Desktop / Mobile / FLET_APP_WEB) [Planned]"]
            WEB_DASH["WebDashboard ASGI Server<br/>(uvicorn + WS /status + WS /metrics) [Planned]"]
        end
    end

    subgraph NetworkBoundary ["Network Security Boundary"]
        ROBOTS_HTTP["HTTP/HTTPS Requests<br/>(robots.txt & Crawl Target Sites)"]
    end

    subgraph ExternalServices ["External Cloud Services & Runtimes [Planned]"]
        GOOGLE_NLM["Google NotebookLM Web App<br/>[Planned] (notebooklm.google.com)"]
        IMAP_SERVERS["IMAP Email Gateways<br/>[Planned] (imap.gmail.com / imap.aol.com)"]
        CLOUD_MIRROR["Optional Cloud Storage Sync<br/>[Planned] (S3 / GCS Sync Mirror)"]
    end

    CLI_PROC --> DOMAIN_SVC
    DOMAIN_SVC --> JSON_REPO
    JSON_REPO -->|Atomic File Write & Rename| TMP_FILE
    TMP_FILE -->|Replace| STATE_FILE
    CLI_PROC -->|Read Input| INPUT_DOCS
    CLI_PROC -->|Write Diagnostics| LOGS

    DOMAIN_SVC -->|Ethical Policy Check| ROBOTS_HTTP

    %% Planned external linkages
    CLI_PROC -.->|Subprocess IPC| PLAYWRIGHT_PROC
    PLAYWRIGHT_PROC -.->|HTTPS Auth & Form Upload| GOOGLE_NLM
    CLI_PROC -.->|TLS IMAP Protocol| IMAP_SERVERS
    CLI_PROC -.->|Optional Backup Sync| CLOUD_MIRROR
    TRAY_PROC -.->|IPC Schedule| CLI_PROC
    FLET_UI -.->|Direct Python / EventHub| DOMAIN_SVC
    FLET_UI -.->|In-Process Thread| WEB_DASH

    %% Styling
    classDef runtimeStyle fill:#1d3557,stroke:#457b9d,color:#fff,stroke-width:1px;
    classDef storageStyle fill:#1b4332,stroke:#2d6a4f,color:#fff,stroke-width:1px;
    classDef plannedStyle fill:#333333,stroke:#666666,color:#aaa,stroke-dasharray: 5 5;
    classDef externalStyle fill:#4a4e69,stroke:#9a8c98,color:#fff,stroke-width:1px;

    class CLI_PROC,DOMAIN_SVC,JSON_REPO,TRAY_PROC runtimeStyle;
    class STATE_FILE,TMP_FILE,INPUT_DOCS,LOGS storageStyle;
    class PLAYWRIGHT_PROC,FLET_UI,WEB_DASH plannedStyle;
    class GOOGLE_NLM,IMAP_SERVERS,CLOUD_MIRROR externalStyle;
```

---

## 2. Infrastructure Node Specifications

| Node / Runtime | Platform / Binary Requirements | Network / I-O Protocols | Security & Privacy Boundaries | Status |
|---|---|---|---|---|
| **Python CLI Engine** | Python 3.11+ on Linux/macOS/Windows | Standard I/O, File System Access | Sandboxed local execution; zero elevated root privileges required | Implemented (Layer 0) |
| **State Repository** | Local File System (JSON format) | Atomic File System Replacement (`rename` / `replace`) | Single-writer local lock via atomic replace | Implemented (Layer 0) |
| **Ethical Crawler Policy** | Standard Library (`urllib.parse`, `urllib.robotparser`) | Outbound HTTP/HTTPS GET requests | Respects `robots.txt` disallowed rules & crawl delays | Implemented (Layer 0) |
| **Playwright Subprocess** | Headless Chromium binary (`playwright install chromium`) | Playwright DevTools Protocol (CDP) / HTTPS | Persistent user profile directory; zero credential logging | `[Planned]` (Layer 1) |
| **Universal IMAP Adapter** | Python standard `imaplib` + SSL/TLS | Outbound TLS Port 993 (Gmail, AOL, Outlook) | Password / App Password read-only access for code extraction | `[Planned]` (Layer 2) |
| **Tesseract OCR Engine** | Binary `tesseract` + `liblept` (Leptonica) | Local subprocess stream / CFFI bindings | In-memory image processing; no external data transmission | `[Planned]` (Layer 2) |
| **System Tray Scheduler** | `pystray` + `PIL` (Pillow) | Native OS System Tray APIs | Background background process indicator | `[Planned]` (Layer 3) |

---

## 3. Network & Security Ports Matrix

```mermaid
flowchart TD
    subgraph LocalMachine ["Host Workstation (Local Machine)"]
        CLIENT_ENGINE["notebooklm Engine Process"]
    end

    subgraph ExternalNetwork ["External Network Endpoints"]
        HTTP_WEB["HTTP (Port 80) / HTTPS (Port 443)<br/>Crawl Target Websites & Google Auth"]
        IMAP_TLS["IMAPS (Port 993)<br/>TLS Encrypted Email Verification"]
        CLOUD_BACKUP["HTTPS (Port 443)<br/>Cloud Storage Sync REST API [Planned]"]
    end

    CLIENT_ENGINE -->|Outbound Port 80/443| HTTP_WEB
    CLIENT_ENGINE -->|Outbound Port 993| IMAP_TLS
    CLIENT_ENGINE -->|Outbound Port 443| CLOUD_BACKUP
```

- **Inbound Connections:** None. `notebooklm` exposes zero listening network server ports, eliminating remote network attack vectors.
- **Outbound Connections:** Strictly client-initiated outbound HTTP/HTTPS (for crawling and Playwright remote interaction) and IMAPS (Port 993 for verification email reading).
- **Data Protection at Rest:** `state.json` contains SHA-256 hashes and remote IDs only (no cleartext passwords or document body text stored in state repository). PII data profiles scrubbed prior to diagnostic logging.
