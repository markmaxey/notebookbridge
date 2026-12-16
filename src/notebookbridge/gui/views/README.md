# Use-Case GUI Views (`gui/views/`)

Modular [Flet](https://flet.dev) UI builders organized by the 3 primary use cases (`UC-1`–`UC-3`) and `Settings & Tools` (`ST-1`–`ST-3`).

## Files

| File | Use Case / Section |
| :--- | :--- |
| [__init__.py](__init__.py) | Public view class and builder factory exports |
| [import_export.py](import_export.py) | `UC-1: Import, Process & Export` — Progressive 3-step cards, bookmark checklist, JIT prompts, and async scans |
| [compact_notebook.py](compact_notebook.py) | `UC-2: Compact a Notebook` — Dry-run preview, confirmed in-place replacement vs. new notebook, and unextractable warnings |
| [merge_notebooks.py](merge_notebooks.py) | `UC-3: Merge Notebooks` — 2+ notebook selection, destination collision guard, and unextractable warnings |
| [settings_tools.py](settings_tools.py) | `Settings & Tools` — Minimal setup (`ST-1`), Activity Log & `WebDashboard` (`ST-2`), Diagnostics & Bug Report (`ST-3`) |
