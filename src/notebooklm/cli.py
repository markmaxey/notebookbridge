"""CLI entrypoint compatibility shim for notebooklm."""

import sys

import notebookbridge.cli as _nb_cli

sys.modules["notebooklm.cli"] = _nb_cli
main = _nb_cli.main

if __name__ == "__main__":
    sys.exit(main())
