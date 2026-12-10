Feature: Layer 11.7 Package Distribution Matrix and SPDX SBOM Generator
  As a DevOps engineer
  I want to generate SPDX 2.3 JSON SBOM files and inspect package distribution matrices
  So that software supply chain security and multi-format packaging are validated.

  Scenario: Generate valid SPDX 2.3 JSON SBOM structure
    Given an SPDXSBOMGenerator instance
    When generating an SPDX SBOM for project "notebookbridge" with version "1.0.0"
    Then the SBOM dictionary should contain key "spdxVersion" with value "SPDX-2.3"
    And the SBOM dictionary should contain key "dataLicense" with value "CC0-1.0"
    And the SBOM dictionary should contain key "SPDXID" with value "SPDXRef-DOCUMENT"
    And the SBOM packages list should include root package "notebookbridge" with version "1.0.0"
    And the SBOM relationships list should contain a "DEPENDS_ON" relationship

  Scenario: Export SPDX SBOM to a JSON file
    Given an SPDXSBOMGenerator instance
    When exporting an SPDX SBOM JSON file to a temporary path for project "notebookbridge"
    Then the exported file should exist
    And the exported file should contain valid JSON formatted with indent

  Scenario: Inspect package distribution matrix
    Given a PackageDistributionMatrix instance
    When querying the package distribution matrix
    Then the matrix should contain targets "docker", "rpm", "deb", "pyinstaller", and "npm"
    And each target in the matrix should specify "target", "format", "spec_file", "build_cmd", and "status"

  Scenario: Generate and validate distribution spec templates
    Given a PackageDistributionMatrix instance
    When generating distribution spec templates in a temporary directory
    Then template files for "docker", "rpm", "deb", "pyinstaller", and "npm" should be created
    And validating package specs against the temporary directory should return True for all targets
