# Deterministic Fault Fixtures

Deterministic offline fault fixture manifest (`manifest.json`) used by Capability 41 BDD and [Playwright](https://playwright.dev) E2E suites.

## Contents

- `manifest.json`: Declarative fault catalog (non-UTF8, zero-byte DOCX, OLE2 `.doc`, OneDrive stub, HTTP 429/500, read-only destination, corrupt ledger, malformed config, expired auth, missing browser) paired with builders in [fault_builders.py](../fault_builders.py).
