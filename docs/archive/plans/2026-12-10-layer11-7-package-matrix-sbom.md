# Implementation Plan: Layer 11.7 Package Distribution Matrix & SPDX SBOM Generator

## Overview
Implement SPDX 2.3 JSON SBOM Generator ([src/notebooklm/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py)) and Package Distribution Matrix Inspector/Generator ([src/notebooklm/packaging/distribution.py](../../../src/notebookbridge/packaging/distribution.py)).

## Requirements & Standards
- BDD standard: executable Gherkin `.feature` file ([tests/features/layer11_7_package_matrix_sbom.feature](../../../tests/features/layer11_7_package_matrix_sbom.feature)) and `pytest-bdd` step definitions ([tests/step_defs/test_layer11_7_package_matrix_sbom.py](../../../tests/step_defs/test_layer11_7_package_matrix_sbom.py)).
- Verification: `uv run pytest`, `uv run ty check`, `uv run ruff check .` must pass.

## Task 1: SPDX SBOM Generator
- File: [src/notebooklm/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py)
- Features:
  - `SPDXSBOMGenerator`:
    - `generate_spdx_sbom(project_name: str = "notebookbridge", version: str = __version__) -> dict[str, Any]`
      - Returns valid SPDX 2.3 JSON schema structure (`spdxVersion`, `dataLicense`, `SPDXID`, `name`, `documentNamespace`, `creationInfo`, `packages`, `relationships`).
      - Populates package metadata (name, version, license, supplier/origin, SHA256 checksums).
    - `export_sbom_json(output_path: Path, project_name: str = "notebookbridge") -> Path`

## Task 2: Package Distribution Matrix
- File: [src/notebooklm/packaging/distribution.py](../../../src/notebookbridge/packaging/distribution.py)
- Features:
  - `PackageDistributionMatrix`:
    - `get_package_matrix() -> dict[str, dict[str, Any]]`: metadata for PyInstaller, Docker, RPM, DEB, NPM packages.
    - `validate_package_specs(root_dir: Path) -> dict[str, bool]`: checks presence and validity of spec files.
    - `generate_distribution_specs(output_dir: Path) -> dict[str, Path]`: creates default spec templates for Dockerfile, RPM `.spec`, DEB `control`, PyInstaller `.spec`, and NPM `package.json`.

## Task 3: BDD Test Suite
- Feature: [tests/features/layer11_7_package_matrix_sbom.feature](../../../tests/features/layer11_7_package_matrix_sbom.feature)
- Step Defs: [tests/step_defs/test_layer11_7_package_matrix_sbom.py](../../../tests/step_defs/test_layer11_7_package_matrix_sbom.py)
