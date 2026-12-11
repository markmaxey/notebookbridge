# -*- mode: python ; coding: utf-8 -*-

import os
from pathlib import Path

block_cipher = None

spec_dir = Path(SPECPATH)
if (spec_dir / "src" / "notebookbridge" / "cli" / "__init__.py").exists():
    root_dir = spec_dir
elif (spec_dir.parent / "src" / "notebookbridge" / "cli" / "__init__.py").exists():
    root_dir = spec_dir.parent
elif (spec_dir / "src" / "notebooklm" / "cli.py").exists():
    root_dir = spec_dir
elif (spec_dir.parent / "src" / "notebooklm" / "cli.py").exists():
    root_dir = spec_dir.parent
else:
    root_dir = spec_dir

if (root_dir / "src" / "notebookbridge" / "cli" / "__init__.py").exists():
    entrypoint = str((root_dir / "src" / "notebookbridge" / "cli" / "__init__.py").resolve())
else:
    entrypoint = str((root_dir / "src" / "notebooklm" / "cli.py").resolve())
src_dir = str((root_dir / "src").resolve())

a = Analysis(
    [entrypoint],
    pathex=[src_dir],
    binaries=[],
    datas=[],
    hiddenimports=[
        "notebookbridge",
        "notebookbridge.cli",
        "notebookbridge.gui",
        "notebookbridge.gui.dashboard",
        "notebookbridge.gui.wizard",
        "notebookbridge.gui.help_linker",
        "notebookbridge.gui.diagnostics",
        "notebookbridge.adapters",
        "notebookbridge.extractors",
        "notebookbridge.services",
        "notebookbridge.domain",
        "notebookbridge.utils",
        "notebookbridge.utils.packaging",
        "notebookbridge.utils.diagnostics",
        "notebooklm",
        "notebooklm.cli",
        "notebooklm.gui",
        "notebooklm.gui.dashboard",
        "notebooklm.gui.wizard",
        "notebooklm.gui.help_linker",
        "notebooklm.gui.diagnostics",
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
