"""Executable module entrypoint for python -m notebookbridge.cli."""

import sys

from notebookbridge.cli import main

if __name__ == "__main__":
    sys.exit(main())
