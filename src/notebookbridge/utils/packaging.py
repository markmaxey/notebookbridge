"""PyInstaller packaging helpers for NotebookLM binary compilation."""

from pathlib import Path

DEFAULT_SPEC_CONTENT = """# -*- mode: python ; coding: utf-8 -*-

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
        if path.parent and str(path.parent) != ".":
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULT_SPEC_CONTENT, encoding="utf-8")

    return DEFAULT_SPEC_CONTENT


def get_build_options() -> list[str]:
    """Get CLI build options for PyInstaller compilation.

    Returns:
        List of command-line arguments for PyInstaller execution.
    """
    return ["packaging/notebooklm.spec", "--noconfirm", "--clean"]


def compile_executable(
    spec_path: str = "packaging/notebooklm.spec",
    *,
    clean: bool = True,
) -> list[str]:
    """Get CLI command arguments for compiling NotebookLM CLI executable.

    Args:
        spec_path: Path to the PyInstaller spec file.
        clean: Whether to include --clean flag.

    Returns:
        List of command argument strings for PyInstaller execution.
    """
    cmd = ["pyinstaller", spec_path, "--noconfirm"]
    if clean:
        cmd.append("--clean")
    return cmd


def compile_binary(
    spec_path: str = "packaging/notebooklm.spec",
    *,
    clean: bool = True,
) -> list[str]:
    """Alias for compile_executable."""
    return compile_executable(spec_path=spec_path, clean=clean)
