# Packaging Specifications

Build specifications for standalone binaries via [PyInstaller](https://pyinstaller.org) and Linux `.rpm` packages.

```mermaid
flowchart LR
    PyProject["pyproject.toml"] --> Spec["notebookbridge.spec (PyInstaller)"]
    PyProject --> RPM["notebookbridge-rpm.spec (RPM)"]
    Spec --> Bin["Standalone Executable"]
    RPM --> Pkg["Linux RPM Package"]
```

## Files

| File | Description |
| :--- | :--- |
| [notebookbridge.spec](notebookbridge.spec) | [PyInstaller](https://pyinstaller.org) bundle specification used in CI smoke probes and releases |
| [notebookbridge-rpm.spec](notebookbridge-rpm.spec) | RPM specfile synchronized with `pyproject.toml` version via [sync_version.py](../scripts/sync_version.py) |
