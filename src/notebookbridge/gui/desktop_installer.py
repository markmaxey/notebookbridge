"""OS Desktop installer and shortcut configuration generator for Linux, Windows, and macOS."""

import json
from dataclasses import dataclass
from pathlib import Path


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
    product_code: str = "12345678-1234-1234-1234-123456789012"
    upgrade_code: str = "87654321-4321-4321-4321-210987654321"
    exec_path: str = "notebookbridge-gui.exe"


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
            f"Name={app_name}",
            f"Exec={exec_cmd}",
            f"Icon={icon_path}",
            f"Comment={comment}",
            f"Terminal={'true' if terminal else 'false'}",
            f"Categories={categories}",
        ]
        return "\n".join(lines) + "\n"

    def generate_wix_msi_spec(
        self,
        app_name: str = "NotebookBridge Desktop",
        version: str = "1.0.0",
        manufacturer: str = "NotebookBridge Community",
        product_code: str = "12345678-1234-1234-1234-123456789012",
        upgrade_code: str = "87654321-4321-4321-4321-210987654321",
        exec_name: str = "notebookbridge-gui.exe",
    ) -> str:
        """Generate WiX XML configuration string for building Windows .msi packages.

        Args:
            app_name: Application name.
            version: Product version string.
            manufacturer: Publisher or author name.
            product_code: GUID string for WiX Product Id.
            upgrade_code: GUID string for WiX UpgradeCode.
            exec_name: Target executable binary name.

        Returns:
            WiX XML string.
        """
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
    <Product Id="{product_code}" Name="{app_name}" Language="1033" Version="{version}"
             Manufacturer="{manufacturer}" UpgradeCode="{upgrade_code}">
        <Package InstallerVersion="200" Compressed="yes" InstallScope="perMachine" />
        <MediaTemplate EmbedCab="yes" />
        <Directory Id="TARGETDIR" Name="SourceDir">
            <Directory Id="ProgramFilesFolder">
                <Directory Id="INSTALLFOLDER" Name="{app_name}">
                    <Component Id="MainExecutable" Guid="*">
                        <File Id="ExecFile" Source="{exec_name}" KeyPath="yes" />
                        <Shortcut Id="ApplicationDesktopShortcut" Directory="DesktopFolder"
                                  Name="{app_name}" Target="[INSTALLFOLDER]{exec_name}"
                                  WorkingDirectory="INSTALLFOLDER" />
                    </Component>
                    <Directory Id="InternalDir" Name="_internal" />
                </Directory>
            </Directory>
            <Directory Id="DesktopFolder" Name="Desktop" />
        </Directory>
        <ComponentGroup Id="OnedirBundleComponents" Directory="InternalDir">
            <Component Id="OnedirInternalFiles" Guid="*">
                <CreateFolder />
            </Component>
        </ComponentGroup>
        <Feature Id="ProductFeature" Title="{app_name}" Level="1">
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
