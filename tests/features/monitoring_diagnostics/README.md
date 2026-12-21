# Gherkin Features: `monitoring_diagnostics`

WebDashboard, WebSockets, system metrics, tray scheduler, source inspector, diagnostics, bug reporter, and webhooks.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["monitoring_diagnostics"]
    Dom --> F0["bug_reporter.feature"]
    Dom --> F1["cloud_sync.feature"]
    Dom --> F2["diagnostics.feature"]
    Dom --> F3["dual_mode_runtime_progress.feature"]
    Dom --> F4["gui_dashboard.feature"]
    Dom --> F5["gui_live_monitor.feature"]
    Dom --> F6["gui_studio_monitor_diagnostics.feature"]
    Dom --> F7["hardened_event_hub.feature"]
    Dom --> F8["preflight_session_health.feature"]
    Dom --> F9["source_inspector_dashboard.feature"]
    Dom --> F10["system_benchmarks_audit.feature"]
    Dom --> F11["system_metrics.feature"]
    Dom --> F12["tray_scheduler.feature"]
    Dom --> F13["web_dashboard.feature"]
    Dom --> F14["web_sockets_event_stream.feature"]
    Dom --> F15["webhook_relay.feature"]
    Dom --> F16["os_scheduled_background_sync.feature"]
    Dom --> F17["consolidated_health_and_bug_report.feature"]
    Dom --> F18["gui_async_and_service_boundaries.feature"]
    Dom --> F19["cap42_dashboard_emit_error_handling.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [bug_reporter.feature](bug_reporter.feature) | 1-Click PII-Scrubbed GitHub Bug Reporter | 5 | Capability 11 (11.6), Capability 11 (11.6) | [test_bug_reporter.py](../../step_defs/monitoring_diagnostics/test_bug_reporter.py) |
| [cloud_sync.feature](cloud_sync.feature) | Optional Cloud Sync and Multi-Account Profile Gateway | 4 | Capability 3 (3.5), Capability 3 (3.5) | [test_cloud_sync.py](../../step_defs/monitoring_diagnostics/test_cloud_sync.py) |
| [diagnostics.feature](diagnostics.feature) | PII-Free Diagnostic Support Exporter | 3 | Capability 3 (3.1), Capability 3 (3.1) | [test_diagnostics.py](../../step_defs/monitoring_diagnostics/test_diagnostics.py) |
| [dual_mode_runtime_progress.feature](dual_mode_runtime_progress.feature) | 24.4 Dual-Mode Local/Remote Runtime & Live Progress Notifications | 2 | Capability 24 (24.4), Capability 24 (24.4) | [test_dual_mode_runtime_progress.py](../../step_defs/monitoring_diagnostics/test_dual_mode_runtime_progress.py) |
| [gui_dashboard.feature](gui_dashboard.feature) | Source Inspector and Sync History Dashboard | 3 | Capability 3 (3.4), Capability 3 (3.4) | [test_gui_dashboard.py](../../step_defs/monitoring_diagnostics/test_gui_dashboard.py) |
| [gui_live_monitor.feature](gui_live_monitor.feature) | 18 Desktop GUI Non-Technical Wizard & System Tray Live Monitor | 2 | Capability 18 (18.1), Capability 18 (18.1), Capability 18 (18.2), Capability 18 (18.2) | [test_gui_live_monitor.py](../../step_defs/monitoring_diagnostics/test_gui_live_monitor.py) |
| [gui_studio_monitor_diagnostics.feature](gui_studio_monitor_diagnostics.feature) | 25.5 Audio Studio, Monitor, Tray, State Inspector & Diagnostics GUI Workspace | 6 | Capability 25 (25.5), Capability 25 (25.5) | [test_gui_studio_monitor_diagnostics.py](../../step_defs/monitoring_diagnostics/test_gui_studio_monitor_diagnostics.py) |
| [hardened_event_hub.feature](hardened_event_hub.feature) | Hardened Async WebSockets Subscriber Event Hub | 5 | Capability 7 (7.1), Capability 7 (7.1) | [test_hardened_event_hub.py](../../step_defs/monitoring_diagnostics/test_hardened_event_hub.py) |
| [os_scheduled_background_sync.feature](os_scheduled_background_sync.feature) | 31.4 Cross-Platform OS Background Scheduling and GUI Schedule Controls | 3 | Capability 31 (31.4) — Completed | [test_os_scheduled_background_sync.py](../../step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py) |
| [preflight_session_health.feature](preflight_session_health.feature) | Fast Preflight Session Health Checker & System Tray Warning | 3 | Capability 19 (19.3), Capability 19 (19.3) | [test_preflight_session_health.py](../../step_defs/monitoring_diagnostics/test_preflight_session_health.py) |
| [source_inspector_dashboard.feature](source_inspector_dashboard.feature) | Advanced Source Inspector and Sync History Dashboard | 5 | Capability 3 (3.4), Capability 3 (3.4) | [test_source_inspector_dashboard.py](../../step_defs/monitoring_diagnostics/test_source_inspector_dashboard.py) |
| [system_benchmarks_audit.feature](system_benchmarks_audit.feature) | Feature 38 End-to-End System Benchmarks & Performance Audit Metrics | 2 | Capability 5 (5.3), Capability 5 (5.3) | [test_system_benchmarks_audit.py](../../step_defs/monitoring_diagnostics/test_system_benchmarks_audit.py) |
| [system_metrics.feature](system_metrics.feature) | System Metrics Collection and Observability Router | 3 | Capability 7 (7.2), Capability 7 (7.2) | [test_system_metrics.py](../../step_defs/monitoring_diagnostics/test_system_metrics.py) |
| [tray_scheduler.feature](tray_scheduler.feature) | System Tray Adapter and Background Scheduler | 4 | Capability 3 (3.2), Capability 3 (3.2) | [test_tray_scheduler.py](../../step_defs/monitoring_diagnostics/test_tray_scheduler.py) |
| [web_dashboard.feature](web_dashboard.feature) | [FastAPI](https://fastapi.tiangolo.com) Web Dashboard & Event Hub Service | 9 | Capability 5 (5.1), Capability 5 (5.1) | [test_web_dashboard.py](../../step_defs/monitoring_diagnostics/test_web_dashboard.py) |
| [web_sockets_event_stream.feature](web_sockets_event_stream.feature) | WebSockets Event Stream Hub | 3 | Capability 5 (5.2), Capability 5 (5.2) | [test_web_sockets_event_stream.py](../../step_defs/monitoring_diagnostics/test_web_sockets_event_stream.py) |
| [webhook_relay.feature](webhook_relay.feature) | Multi-Target Webhook Relay Hub | 13 | Capability 12 (12.3), Capability 12 (12.3) | [test_webhook_relay.py](../../step_defs/monitoring_diagnostics/test_webhook_relay.py) |
| [consolidated_health_and_bug_report.feature](consolidated_health_and_bug_report.feature) | System Health Check and Non-gh GitHub Bug Reporting | 2 | Capability 34 (34.3) — Completed | [test_consolidated_health_and_bug_report.py](../../step_defs/monitoring_diagnostics/test_consolidated_health_and_bug_report.py) |
| [gui_async_and_service_boundaries.feature](gui_async_and_service_boundaries.feature) | Thread-Safe Targeted Updates, Busy States, and Thin View Services | 2 | Capability 35 (35.3) — Completed | [test_gui_async_and_service_boundaries.py](../../step_defs/monitoring_diagnostics/test_gui_async_and_service_boundaries.py) |
| [cap42_dashboard_emit_error_handling.feature](cap42_dashboard_emit_error_handling.feature) | Web Dashboard Emit Error Handling and Watchlist Webhook Persistence | 2 | Capability 42 (42.5) — Planned | *Planned (Stage D)* |
