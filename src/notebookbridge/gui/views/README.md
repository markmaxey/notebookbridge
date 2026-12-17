# 5-Destination GUI Views (`gui/views/`)

Modular [Flet](https://flet.dev) UI builders organized by the 5 primary destinations (`Update Notebook`, `Source Library`, `Compact a Notebook`, `Merge Notebooks`, and `Settings & Tools`).

## Files

| File | Destination / Section |
| :--- | :--- |
| [__init__.py](__init__.py) | Public view class and builder factory exports |
| [import_export.py](import_export.py) | `Update Notebook` — Progressive 3-step cards, bookmark checklist, JIT prompts, and async scans |
| [source_library.py](source_library.py) | `Source Library` — Source search, filter, and staging management |
| [compact_notebook.py](compact_notebook.py) | `Compact a Notebook` — Dry-run preview, confirmed in-place replacement vs. new notebook, and unextractable warnings |
| [merge_notebooks.py](merge_notebooks.py) | `Merge Notebooks` — 2+ notebook selection, destination collision guard, and unextractable warnings |
| [settings_tools.py](settings_tools.py) | `Settings & Tools` — Setup & Preferences, Activity Log & `WebDashboard`, Diagnostics & Bug Report |
