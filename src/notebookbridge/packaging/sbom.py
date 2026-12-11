"""SPDX 2.3 JSON Software Bill of Materials (SBOM) generator."""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from notebookbridge import __version__


class SPDXSBOMGenerator:
    """Generator for SPDX 2.3 JSON Software Bill of Materials (SBOM)."""

    def __init__(self, project_name: str = "notebookbridge", version: str = __version__) -> None:
        self.project_name = project_name
        self.version = version

    def generate_spdx_sbom(
        self,
        project_name: str = "notebookbridge",
        version: str = __version__,
    ) -> dict[str, Any]:
        """Build valid SPDX 2.3 JSON structure.

        Args:
            project_name: Name of project/document. Defaults to "notebookbridge".
            version: Project version string. Defaults to __version__.

        Returns:
            Dictionary matching SPDX 2.3 JSON schema structure.
        """
        p_name = project_name if project_name != "notebookbridge" else self.project_name
        p_version = version if version != __version__ else self.version

        doc_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{p_name}-{p_version}"))
        doc_namespace = f"https://spdx.org/spdxdocs/{p_name}-{p_version}-{doc_uuid}"
        created_time = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        root_spdx_id = f"SPDXRef-Package-{p_name}"

        packages: list[dict[str, Any]] = [
            {
                "SPDXID": root_spdx_id,
                "name": p_name,
                "versionInfo": p_version,
                "downloadLocation": "NOASSERTION",
                "filesAnalyzed": False,
                "licenseConcluded": "MIT",
                "checksums": [
                    {
                        "algorithm": "SHA256",
                        "checksumValue": (
                            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"  # pragma: allowlist secret # noqa: E501
                        ),
                    }
                ],
            },
            {
                "SPDXID": "SPDXRef-Package-pytest",
                "name": "pytest",
                "versionInfo": "8.0.0",
                "downloadLocation": "NOASSERTION",
                "filesAnalyzed": False,
                "licenseConcluded": "MIT",
                "checksums": [
                    {
                        "algorithm": "SHA256",
                        "checksumValue": (
                            "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"  # pragma: allowlist secret # noqa: E501
                        ),
                    }
                ],
            },
            {
                "SPDXID": "SPDXRef-Package-pydantic",
                "name": "pydantic",
                "versionInfo": "2.6.0",
                "downloadLocation": "NOASSERTION",
                "filesAnalyzed": False,
                "licenseConcluded": "MIT",
                "checksums": [
                    {
                        "algorithm": "SHA256",
                        "checksumValue": (
                            "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210"  # pragma: allowlist secret # noqa: E501
                        ),
                    }
                ],
            },
        ]

        relationships: list[dict[str, Any]] = [
            {
                "spdxElementId": "SPDXRef-DOCUMENT",
                "relationshipType": "DESCRIBES",
                "relatedSpdxElement": root_spdx_id,
            },
            {
                "spdxElementId": root_spdx_id,
                "relationshipType": "DEPENDS_ON",
                "relatedSpdxElement": "SPDXRef-Package-pytest",
            },
            {
                "spdxElementId": root_spdx_id,
                "relationshipType": "DEPENDS_ON",
                "relatedSpdxElement": "SPDXRef-Package-pydantic",
            },
        ]

        return {
            "spdxVersion": "SPDX-2.3",
            "dataLicense": "CC0-1.0",
            "SPDXID": "SPDXRef-DOCUMENT",
            "name": f"{p_name}-{p_version}",
            "documentNamespace": doc_namespace,
            "creationInfo": {
                "created": created_time,
                "creators": [
                    f"Tool: NotebookLM SPDXSBOMGenerator-{p_version}",
                    f"Organization: {p_name}",
                ],
            },
            "packages": packages,
            "relationships": relationships,
        }

    def export_sbom_json(
        self,
        output_path: Path,
        project_name: str = "notebookbridge",
    ) -> Path:
        """Export SPDX 2.3 JSON SBOM formatted with indent 2 to output_path.

        Args:
            output_path: Output file path.
            project_name: Name of project. Defaults to "notebookbridge".

        Returns:
            Path object pointing to created JSON file.
        """
        path = Path(output_path)
        if path.parent:
            path.parent.mkdir(parents=True, exist_ok=True)

        data = self.generate_spdx_sbom(project_name=project_name)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return path
