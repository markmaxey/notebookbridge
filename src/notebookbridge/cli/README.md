# CLI Package (`cli/`)

Command-line dispatcher exposing the `notebookbridge` entrypoint (`8` subcommands) and PII-scrubbed GitHub bug-report generator.

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | CLI parser and `COMMAND_HANDLERS` (`auth`, `consolidate`, `test-health`, `sync-state`, `extract-notebook`, `bug-report`, `gui`, `web-dashboard`) |
| [__main__.py](__main__.py) | `python -m notebookbridge.cli` module execution entrypoint |
| [bug_reporter.py](bug_reporter.py) | 1-click PII-scrubbed Markdown bug report & GitHub issue URL builder |
