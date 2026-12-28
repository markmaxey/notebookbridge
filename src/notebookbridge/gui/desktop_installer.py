"""OS Desktop installer and shortcut configuration generator for Linux, Windows, and macOS."""

import hashlib
import html
import json
import uuid
from dataclasses import dataclass
from pathlib import Path

_WIX_COMPONENT_NAMESPACE = uuid.UUID("7f1e6b3a-4e2d-4c8f-9b1a-3d5e7f9a0b2c")


def _wix_id(prefix: str, rel_posix: str) -> str:
    """Return a deterministic, valid WiX identifier (<= 72 chars)."""
    digest = hashlib.sha256(rel_posix.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{digest}"


def _wix_guid(rel_posix: str) -> str:
    """Return a deterministic uppercase GUID for a WiX component."""
    return str(uuid.uuid5(_WIX_COMPONENT_NAMESPACE, rel_posix)).upper()


def _build_harvest_components(
    subdirs: list[tuple[str, str]],
    files: list[tuple[str, str]],
    *,
    install_scope: str,
    esc_manufacturer: str,
    esc_app_name: str,
) -> list[str]:
    """Emit WiX Component XML lines for harvested subdirectories and files."""
    cmp_lines: list[str] = []
    if install_scope == "perUser":
        for dir_id, rel_posix in subdirs:
            cmp_id = _wix_id("IntDirCmp", rel_posix)
            cmp_guid = _wix_guid(f"dir:{rel_posix}")
            reg_name = _wix_id("d", rel_posix)
            rm_id = _wix_id("IntRm", rel_posix)
            reg_line = (
                f'                <RegistryValue Root="HKCU" '
                f'Key="Software\\{esc_manufacturer}\\{esc_app_name}\\Dirs" '
                f'Name="{reg_name}" Type="integer" Value="1" KeyPath="yes" />'
            )
            rm_line = (
                f'                <RemoveFolder Id="{rm_id}" Directory="{dir_id}" On="uninstall" />'
            )
            cmp_lines.extend(
                [
                    f'            <Component Id="{cmp_id}" Guid="{cmp_guid}" Directory="{dir_id}">',
                    "                <CreateFolder />",
                    reg_line,
                    rm_line,
                    "            </Component>",
                ]
            )

    for rel_posix, dir_id in files:
        cmp_id = _wix_id("IntCmp", rel_posix)
        cmp_guid = _wix_guid(f"file:{rel_posix}")
        file_id = _wix_id("IntFile", rel_posix)
        source_win = html.escape(f"_internal/{rel_posix}".replace("/", "\\"), quote=True)
        if install_scope == "perUser":
            reg_name = _wix_id("f", rel_posix)
            reg_line = (
                f'                <RegistryValue Root="HKCU" '
                f'Key="Software\\{esc_manufacturer}\\{esc_app_name}\\Files" '
                f'Name="{reg_name}" Type="integer" Value="1" KeyPath="yes" />'
            )
            cmp_lines.extend(
                [
                    f'            <Component Id="{cmp_id}" Guid="{cmp_guid}" Directory="{dir_id}">',
                    f'                <File Id="{file_id}" Source="{source_win}" />',
                    reg_line,
                    "            </Component>",
                ]
            )
        else:
            cmp_lines.extend(
                [
                    f'            <Component Id="{cmp_id}" Guid="{cmp_guid}" Directory="{dir_id}">',
                    f'                <File Id="{file_id}" Source="{source_win}" KeyPath="yes" />',
                    "            </Component>",
                ]
            )
    return cmp_lines


def _harvest_internal_tree(
    internal_dir: Path,
    *,
    install_scope: str,
    esc_manufacturer: str,
    esc_app_name: str,
) -> tuple[str, str]:
    """Build nested WiX Directory XML and Component XML for ``_internal/``.

    Returns:
        Tuple of ``(nested_dir_xml, component_xml)``.
    """
    if not internal_dir.is_dir():
        return "", ""

    subdirs: list[tuple[str, str]] = []
    files: list[tuple[str, str]] = []

    def _build_dirs(current: Path, parent_rel: str, indent: str) -> list[str]:
        lines: list[str] = []
        for entry in sorted(current.iterdir(), key=lambda p: p.name):
            rel_posix = f"{parent_rel}/{entry.name}" if parent_rel else entry.name
            if entry.is_dir():
                dir_id = _wix_id("IntDir", rel_posix)
                subdirs.append((dir_id, rel_posix))
                esc_name = html.escape(entry.name, quote=True)
                child_lines = _build_dirs(entry, rel_posix, indent + "    ")
                if child_lines:
                    lines.append(f'{indent}<Directory Id="{dir_id}" Name="{esc_name}">')
                    lines.extend(child_lines)
                    lines.append(f"{indent}</Directory>")
                else:
                    lines.append(f'{indent}<Directory Id="{dir_id}" Name="{esc_name}" />')
            elif entry.is_file():
                parent_id = _wix_id("IntDir", parent_rel) if parent_rel else "InternalDir"
                files.append((rel_posix, parent_id))
        return lines

    dir_lines = _build_dirs(internal_dir, "", "                        ")
    subdirs.sort(key=lambda item: item[1])
    files.sort(key=lambda item: item[0])
    cmp_lines = _build_harvest_components(
        subdirs,
        files,
        install_scope=install_scope,
        esc_manufacturer=esc_manufacturer,
        esc_app_name=esc_app_name,
    )
    nested_dir_xml = "\n".join(dir_lines) + "\n" if dir_lines else ""
    component_xml = "\n".join(cmp_lines) + "\n" if cmp_lines else ""
    return nested_dir_xml, component_xml


def _sanitize_desktop_value(value: str) -> str:
    """Strip CR/LF characters to prevent .desktop entry key injection."""
    return value.replace("\r", " ").replace("\n", " ")


@dataclass
class DesktopShortcutConfig:
    """Configuration for Linux .desktop entry generation."""

    app_name: str = "NotebookBridge Desktop"
    exec_cmd: str = "notebookbridge-gui"
    icon_path: str = "/usr/share/icons/hicolor/512x512/apps/notebookbridge.png"
    comment: str = "NotebookBridge Desktop Application"
    categories: str = "Utility;Development;"
    terminal: bool = False


@dataclass
class WixMsiConfig:
    """Configuration for Windows WiX MSI installer XML spec generation."""

    app_name: str = "NotebookBridge Desktop"
    version: str = "1.0.0"
    manufacturer: str = "NotebookBridge Community"
    product_code: str = "*"
    upgrade_code: str = "87654321-4321-4321-4321-210987654321"
    exec_path: str = "notebookbridge-gui.exe"
    install_scope: str = "perUser"
    include_desktop_shortcut: bool = True


@dataclass
class DmgConfig:
    """Configuration for macOS DMG disk image creation via create-dmg."""

    title: str = "NotebookBridge Desktop"
    icon: str = "notebookbridge.icns"
    bg_image: str = "background.png"
    app_bundle: str = "NotebookBridge.app"
    icon_size: int = 128
    window_size: tuple[int, int] = (600, 400)


class DesktopInstallerGenerator:
    """Generates platform-specific installer configs and desktop shortcuts."""

    def generate_desktop_shortcut(
        self,
        app_name: str = "NotebookBridge Desktop",
        exec_cmd: str = "notebookbridge-gui",
        icon_path: str = "/usr/share/icons/hicolor/512x512/apps/notebookbridge.png",
        comment: str = "NotebookBridge Desktop Application",
        categories: str = "Utility;Development;",
        terminal: bool = False,  # noqa: FBT001, FBT002
    ) -> str:
        """Generate Linux .desktop shortcut file content.

        Args:
            app_name: Application display name.
            exec_cmd: Command or binary path to execute.
            icon_path: Absolute path to application icon.
            comment: Tooltip/description text.
            categories: Semicolon-separated desktop categories.
            terminal: Whether to launch inside a terminal emulator.

        Returns:
            Formatted .desktop file string.
        """
        lines = [
            "[Desktop Entry]",
            "Type=Application",
            f"Name={_sanitize_desktop_value(app_name)}",
            f"Exec={_sanitize_desktop_value(exec_cmd)}",
            f"Icon={_sanitize_desktop_value(icon_path)}",
            f"Comment={_sanitize_desktop_value(comment)}",
            f"Terminal={'true' if terminal else 'false'}",
            f"Categories={_sanitize_desktop_value(categories)}",
        ]
        return "\n".join(lines) + "\n"

    def generate_wix_msi_spec(
        self,
        app_name: str = "NotebookBridge Desktop",
        version: str = "1.0.0",
        manufacturer: str = "NotebookBridge Community",
        product_code: str = "*",
        upgrade_code: str = "87654321-4321-4321-4321-210987654321",
        exec_name: str = "notebookbridge-gui.exe",
        *,
        cli_exec_name: str | None = "notebookbridge.exe",
        install_scope: str = "perUser",
        include_desktop_shortcut: bool = True,
        dist_dir: str | Path | None = None,
    ) -> str:
        """Generate WiX XML configuration string for building Windows .msi packages.

        Args:
            app_name: Application name.
            version: Product version string.
            manufacturer: Publisher or author name.
            product_code: GUID string (or "*" for auto-generated) for WiX Product Id.
            upgrade_code: GUID string for WiX UpgradeCode.
            exec_name: Target GUI executable binary name used by shortcuts.
            cli_exec_name: Optional companion CLI executable installed alongside
                ``exec_name`` (skipped when empty or equal to ``exec_name``).
            install_scope: WiX InstallScope ("perUser" default or "perMachine").
            include_desktop_shortcut: Whether to emit a DesktopFolder shortcut.
            dist_dir: Optional PyInstaller ``--onedir`` root directory whose
                ``_internal/`` tree will be harvested into WiX components.

        Returns:
            WiX XML string.
        """
        esc_app_name = html.escape(app_name, quote=True)
        esc_version = html.escape(version, quote=True)
        esc_manufacturer = html.escape(manufacturer, quote=True)
        esc_product_code = html.escape(product_code, quote=True)
        esc_upgrade_code = html.escape(upgrade_code, quote=True)
        esc_exec_name = html.escape(exec_name, quote=True)
        esc_scope = html.escape(install_scope, quote=True)
        root_folder = "LocalAppDataFolder" if install_scope == "perUser" else "ProgramFilesFolder"
        nested_dir_xml = ""
        harvested_components_xml = ""
        if dist_dir is not None:
            nested_dir_xml, harvested_components_xml = _harvest_internal_tree(
                Path(dist_dir) / "_internal",
                install_scope=install_scope,
                esc_manufacturer=esc_manufacturer,
                esc_app_name=esc_app_name,
            )
        internal_dir_block = (
            (
                '                    <Directory Id="InternalDir" Name="_internal">\n'
                f"{nested_dir_xml}"
                "                    </Directory>"
            )
            if nested_dir_xml
            else '                    <Directory Id="InternalDir" Name="_internal" />'
        )
        desktop_shortcut_xml = (
            (
                '                        <Shortcut Id="ApplicationDesktopShortcut" '
                'Directory="DesktopFolder"\n'
                f'                                  Name="{esc_app_name}" '
                f'Target="[INSTALLFOLDER]{esc_exec_name}"\n'
                '                                  WorkingDirectory="INSTALLFOLDER" />\n'
            )
            if include_desktop_shortcut
            else ""
        )
        desktop_dir_xml = (
            '            <Directory Id="DesktopFolder" Name="Desktop" />\n'
            if include_desktop_shortcut
            else ""
        )
        file_keypath = "" if install_scope == "perUser" else ' KeyPath="yes"'
        per_user_reg_xml = (
            '                        <RegistryValue Root="HKCU" '
            f'Key="Software\\{esc_manufacturer}\\{esc_app_name}" '
            'Name="installed" Type="integer" Value="1" KeyPath="yes" />\n'
            '                        <RemoveFolder Id="RemoveInstallFolder" '
            'Directory="INSTALLFOLDER" On="uninstall" />\n'
            if install_scope == "perUser"
            else ""
        )
        internal_key_xml = (
            '                <RegistryValue Root="HKCU" '
            f'Key="Software\\{esc_manufacturer}\\{esc_app_name}" '
            'Name="internal_dir" Type="integer" Value="1" KeyPath="yes" />\n'
            '                <RemoveFolder Id="RemoveInternalDir" '
            'Directory="InternalDir" On="uninstall" />\n'
            if install_scope == "perUser"
            else ""
        )
        main_guid = "A7B3E2D1-6C0F-4D8A-9B5E-1F2C3D4E5F6A" if install_scope == "perUser" else "*"
        include_cli_exe = bool(cli_exec_name) and cli_exec_name != exec_name
        cli_component_xml = ""
        cli_component_ref_xml = ""
        if include_cli_exe and cli_exec_name is not None:
            esc_cli_exec = html.escape(cli_exec_name, quote=True)
            cli_guid = "C9D5E4F3-8E2B-4FA0-B6D7-1A3E9F5C2B8D" if install_scope == "perUser" else "*"
            cli_reg_xml = (
                '                        <RegistryValue Root="HKCU" '
                f'Key="Software\\{esc_manufacturer}\\{esc_app_name}" '
                'Name="cli_installed" Type="integer" Value="1" KeyPath="yes" />\n'
                if install_scope == "perUser"
                else ""
            )
            cli_component_xml = (
                f'                    <Component Id="CliExecutable" Guid="{cli_guid}">\n'
                f'                        <File Id="CliExecFile" Source="{esc_cli_exec}"'
                f"{file_keypath} />\n"
                f"{cli_reg_xml}"
                "                    </Component>\n"
            )
            cli_component_ref_xml = '            <ComponentRef Id="CliExecutable" />\n'
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
    <Product Id="{esc_product_code}" Name="{esc_app_name}" Language="1033" Version="{esc_version}"
             Manufacturer="{esc_manufacturer}" UpgradeCode="{esc_upgrade_code}">
        <Package InstallerVersion="200" Compressed="yes" InstallScope="{esc_scope}" />
        <MajorUpgrade
            DowngradeErrorMessage="A newer version of {esc_app_name} is already installed." />
        <MediaTemplate EmbedCab="yes" />
        <Directory Id="TARGETDIR" Name="SourceDir">
            <Directory Id="{root_folder}">
                <Directory Id="INSTALLFOLDER" Name="{esc_app_name}">
                    <Component Id="MainExecutable" Guid="{main_guid}">
                        <File Id="ExecFile" Source="{esc_exec_name}"{file_keypath} />
                        <Shortcut Id="ApplicationStartMenuShortcut" Directory="ProgramMenuFolder"
                                  Name="{esc_app_name}" Target="[INSTALLFOLDER]{esc_exec_name}"
                                  WorkingDirectory="INSTALLFOLDER" />
{desktop_shortcut_xml}{per_user_reg_xml}                    </Component>
{cli_component_xml}{internal_dir_block}
                </Directory>
            </Directory>
            <Directory Id="ProgramMenuFolder" Name="Programs" />
{desktop_dir_xml}        </Directory>
        <ComponentGroup Id="OnedirBundleComponents">
            <Component Id="OnedirInternalFiles" Guid="B8C4F3E2-7D1A-4E9B-A5C6-0F2D8E4B1A9C"
                       Directory="InternalDir">
                <CreateFolder />
{internal_key_xml}            </Component>
{harvested_components_xml}        </ComponentGroup>
        <Feature Id="ProductFeature" Title="{esc_app_name}" Level="1">
            <ComponentRef Id="MainExecutable" />
{cli_component_ref_xml}            <ComponentGroupRef Id="OnedirBundleComponents" />
        </Feature>
    </Product>
</Wix>"""

    def generate_dmg_spec(
        self,
        title: str = "NotebookBridge Desktop",
        icon: str = "notebookbridge.icns",
        bg_image: str = "background.png",
        app_bundle: str = "NotebookBridge.app",
        icon_size: int = 128,
        window_size: tuple[int, int] = (600, 400),
    ) -> str:
        """Generate create-dmg JSON configuration for building macOS .dmg disk images.

        Args:
            title: Window title for DMG mount.
            icon: Disk image icon file.
            bg_image: Background image file.
            app_bundle: Name/path of .app bundle.
            icon_size: Icon size in pixels.
            window_size: (width, height) tuple for DMG window.

        Returns:
            JSON specification string.
        """
        spec = {
            "title": title,
            "icon": icon,
            "background": bg_image,
            "contents": [
                {"x": 448, "y": 224, "type": "link", "path": "/Applications"},
                {"x": 192, "y": 224, "type": "file", "path": app_bundle},
            ],
            "window": {
                "size": {"width": window_size[0], "height": window_size[1]},
            },
            "icon-size": icon_size,
        }
        return json.dumps(spec, indent=2)

    def write_installer_file(self, target_path: str | Path, content: str) -> Path:
        """Helper to write generated installer content to file.

        Args:
            target_path: File path to save content.
            content: Text or JSON/XML content string.

        Returns:
            Resolved Path object.
        """
        path = Path(target_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path
