"""PyInstaller packaging helpers for NotebookLM binary compilation."""

from pathlib import Path

DEFAULT_SPEC_CONTENT = """# -*- mode: python ; coding: utf-8 -*-

import os
from pathlib import Path

block_cipher = None

spec_dir = Path(SPECPATH)
entrypoint = str((spec_dir.parent / "src" / "notebooklm" / "cli.py").resolve())
src_dir = str((spec_dir.parent / "src").resolve())

a = Analysis(
    [entrypoint],
    pathex=[src_dir],
    binaries=[],
    datas=[],
    hiddenimports=[
        "notebooklm",
        "notebooklm.cli",
        "notebooklm.gui",
        "notebooklm.gui.dashboard",
        "notebooklm.gui.wizard",
        "notebooklm.gui.help_linker",
        "notebooklm.gui.diagnostics",
        "notebooklm.adapters",
        "notebooklm.extractors",
        "notebooklm.services",
        "notebooklm.domain",
        "notebooklm.utils",
        "notebooklm.utils.packaging",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="notebooklm",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
"""


def generate_pyinstaller_spec(output_path: str = "packaging/notebooklm.spec") -> str:
    """Generate PyInstaller spec file for compiling NotebookLM executable.

    Args:
        output_path: Path where spec content will be written.

    Returns:
        String content of the generated PyInstaller spec.
    """
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULT_SPEC_CONTENT, encoding="utf-8")

    return DEFAULT_SPEC_CONTENT


def get_build_options() -> list[str]:
    """Get CLI build options for PyInstaller compilation.

    Returns:
        List of command-line arguments for PyInstaller execution.
    """
    return ["packaging/notebooklm.spec", "--noconfirm", "--clean"]
