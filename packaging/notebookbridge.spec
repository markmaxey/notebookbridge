# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

try:
    from PyInstaller.utils.hooks import collect_all, collect_data_files

    flet_datas = collect_data_files("flet")
    flet_web_datas = collect_data_files("flet_web")
    flet_desktop_datas, flet_desktop_binaries, flet_desktop_hidden = collect_all("flet_desktop")
except Exception:
    flet_datas = []
    flet_web_datas = []
    flet_desktop_datas = []
    flet_desktop_binaries = []
    flet_desktop_hidden = []

block_cipher = None

spec_dir = Path(SPECPATH)
if (spec_dir / "src" / "notebookbridge" / "cli" / "__init__.py").exists():
    root_dir = spec_dir
elif (spec_dir.parent / "src" / "notebookbridge" / "cli" / "__init__.py").exists():
    root_dir = spec_dir.parent
else:
    root_dir = spec_dir

entrypoint = str((root_dir / "src" / "notebookbridge" / "cli" / "__init__.py").resolve())
gui_entrypoint = str((root_dir / "packaging" / "gui_entrypoint.py").resolve())
src_dir = str((root_dir / "src").resolve())

common_datas = (
    flet_datas + flet_web_datas + flet_desktop_datas
    + [(str((root_dir / "docs" / "*.md").resolve()), "docs")]
)
common_hiddenimports = [
    "notebookbridge",
    "notebookbridge.cli",
    "notebookbridge.gui",
    "notebookbridge.gui.config",
    "notebookbridge.gui.theme",
    "notebookbridge.gui.views",
    "notebookbridge.gui.views.add_sync_wizard",
    "notebookbridge.gui.views.import_export",
    "notebookbridge.gui.views.source_library",
    "notebookbridge.gui.views.compact_notebook",
    "notebookbridge.gui.views.merge_notebooks",
    "notebookbridge.gui.views.settings_tools",
    "notebookbridge.gui.state",
    "notebookbridge.gui.pipeline",
    "notebookbridge.gui.targets",
    "notebookbridge.gui.dashboard",
    "notebookbridge.gui.wizard",
    "notebookbridge.gui.help_linker",
    "notebookbridge.gui.diagnostics",
    "notebookbridge.gui.universal_app",
    "notebookbridge.gui.web_dashboard",
    "notebookbridge.gui.bookmark_wizard",
    "notebookbridge.gui.desktop_installer",
    "notebookbridge.adapters",
    "notebookbridge.adapters.web",
    "notebookbridge.adapters.web.routers",
    "notebookbridge.adapters.web.routers.ws",
    "notebookbridge.adapters.web.routers.metrics",
    "notebookbridge.extractors",
    "notebookbridge.services",
    "notebookbridge.services.browser_runtime",
    "notebookbridge.services.media_discovery",
    "notebookbridge.services.transcription_waterfall",
    "notebookbridge.domain",
    "notebookbridge.presets",
    "notebookbridge.packaging",
    "notebookbridge.utils",
    "notebookbridge.utils.cloud_placeholders",
    "notebookbridge.utils.packaging",
    "notebookbridge.utils.diagnostics",
    "uvicorn",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "flet_web",
    "flet_desktop",
] + flet_desktop_hidden

a = Analysis(
    [entrypoint],
    pathex=[src_dir],
    binaries=flet_desktop_binaries,
    datas=common_datas,
    hiddenimports=common_hiddenimports,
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

a_gui = Analysis(
    [gui_entrypoint],
    pathex=[src_dir],
    binaries=flet_desktop_binaries,
    datas=common_datas,
    hiddenimports=common_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz_gui = PYZ(a_gui.pure, a_gui.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="notebookbridge",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
exe_gui = EXE(
    pyz_gui,
    a_gui.scripts,
    [],
    exclude_binaries=True,
    name="notebookbridge-gui",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    exe_gui,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="notebookbridge",
)
