Feature: 26.4 Transitive Python Dependency SPDX 2.3 SBOM Generator

  Scenario: Generating SPDX 2.3 SBOM from uv.lock includes full transitive closure of runtime and test dependencies
    Given an SPDXSBOMGenerator configured with the repository pyproject.toml and uv.lock
    When generating an SPDX 2.3 SBOM for project "notebookbridge"
    Then the packages list should contain the full transitive closure of runtime and dev/test/lint/audit dependencies with DEPENDS_ON and TEST_DEPENDENCY_OF relationships

  Scenario: SBOM packages include real pinned versions, SHA-256 checksums, PURLs, and SPDX license identifiers
    Given an SPDX 2.3 SBOM generated from uv.lock and installed package metadata
    When inspecting dependency package entries such as flet, playwright, cryptography, and pytest
    Then every dependency entry should contain its real locked version, 64-char SHA-256 checksum, pkg:pypi PURL externalRef, and SPDX license string
