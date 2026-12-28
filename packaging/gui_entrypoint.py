# ruff: noqa: INP001
"""Windowless GUI launcher entrypoint for PyInstaller notebookbridge-gui."""

from __future__ import annotations

import sys

from notebookbridge.cli import main as cli_main


def main(argv: list[str] | None = None) -> int:
    """Launch the NotebookBridge GUI via the CLI gui subcommand."""
    args = sys.argv[1:] if argv is None else list(argv)
    return cli_main(["gui", *args])


if __name__ == "__main__":
    raise SystemExit(main())
