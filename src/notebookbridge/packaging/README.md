# Packaging & SBOM Generators (`packaging/`)

Generates package distribution manifests and transitive [SPDX](https://spdx.dev) 2.3 JSON SBOM metadata directly from `uv.lock`.

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Packaging exports |
| [distribution.py](distribution.py) | Package matrix metadata helpers (`.deb`, `.rpm`, `.whl`, [Docker](https://www.docker.com)) |
| [sbom.py](sbom.py) | Transitive `uv.lock` `SPDXSBOMGenerator` (`sbom.spdx.json`) |
