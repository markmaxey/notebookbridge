"""OS Desktop installer and shortcut configuration generator for Linux, Windows, and macOS."""

import html
import json
from dataclasses import dataclass
from pathlib import Path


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
        install_scope: str = "perUser",
        include_desktop_shortcut: bool = True,
    ) -> str:
        """Generate WiX XML configuration string for building Windows .msi packages.

        Args:
            app_name: Application name.
            version: Product version string.
            manufacturer: Publisher or author name.
            product_code: GUID string (or "*" for auto-generated) for WiX Product Id.
            upgrade_code: GUID string for WiX UpgradeCode.
            exec_name: Target executable binary name.
            install_scope: WiX InstallScope ("perUser" default or "perMachine").
            include_desktop_shortcut: Whether to emit a DesktopFolder shortcut.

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
                    <Directory Id="InternalDir" Name="_internal" />
                </Directory>
            </Directory>
            <Directory Id="ProgramMenuFolder" Name="Programs" />
{desktop_dir_xml}        </Directory>
        <ComponentGroup Id="OnedirBundleComponents" Directory="InternalDir">
            <Component Id="OnedirInternalFiles" Guid="B8C4F3E2-7D1A-4E9B-A5C6-0F2D8E4B1A9C">
                <CreateFolder />
{internal_key_xml}            </Component>
        </ComponentGroup>
        <Feature Id="ProductFeature" Title="{esc_app_name}" Level="1">
            <ComponentRef Id="MainExecutable" />
            <ComponentGroupRef Id="OnedirBundleComponents" />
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
