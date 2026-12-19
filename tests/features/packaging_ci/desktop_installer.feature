Feature: Layer 11.4 OS Desktop Installer & Shortcut Generator

  Scenario: Generate Linux desktop entry file
    Given a DesktopInstallerGenerator instance
    When generating a desktop shortcut for application "NotebookLM Pro" with command "/usr/bin/notebookbridge-gui" and icon "/opt/icons/app.png"
    Then the generated shortcut should contain "[Desktop Entry]"
    And the shortcut should contain "Name=NotebookLM Pro"
    And the shortcut should contain "Exec=/usr/bin/notebookbridge-gui"
    And the shortcut should contain "Icon=/opt/icons/app.png"

  Scenario: Generate Windows WiX MSI installer configuration
    Given a DesktopInstallerGenerator instance
    When generating a WiX MSI spec for application "NotebookLM Desktop" with version "1.2.0"
    Then the generated XML string should contain "<Wix"
    And the XML string should contain 'Name="NotebookLM Desktop"'
    And the XML string should contain 'Version="1.2.0"'

  Scenario: Generate macOS create-dmg installer specification
    Given a DesktopInstallerGenerator instance
    When generating a DMG spec for application bundle "NotebookLM.app" with title "NotebookLM Volume"
    Then the generated spec should be valid JSON
    And the JSON spec should contain title "NotebookLM Volume"
    And the JSON spec contents should include app path "NotebookLM.app"

  Scenario: Rebranded NotebookBridge defaults and --onedir WiX ComponentGroup layout
    Given a DesktopInstallerGenerator instance
    When generating default desktop shortcut, WiX MSI, and DMG installer configs
    Then the default shortcut uses NotebookBridge Desktop and notebookbridge-gui
    And the default WiX MSI XML uses NotebookBridge Desktop, notebookbridge-gui.exe, _internal, and ComponentGroup
    And the default DMG spec and DmgConfig use NotebookBridge Desktop, NotebookBridge.app, and notebookbridge.icns
