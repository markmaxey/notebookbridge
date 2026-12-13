"""BDD step definitions for Feature 26.4 Transitive SPDX 2.3 SBOM Generator."""

from __future__ import annotations

import importlib.metadata
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.packaging.sbom import SPDXSBOMGenerator

_FEATURE_FILE = "../features/84_transitive_sbom_generator.feature"
_REPO_ROOT = Path(__file__).resolve().parents[2]
_SPDX_ID_PATTERN = re.compile(r"^[A-Za-z0-9.-]+$")
_SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_FAKE_CHECKSUMS = {
    "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",  # pragma: allowlist secret
    "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210",  # pragma: allowlist secret
}


class _FakeMetadata:
    """Minimal importlib.metadata.PackageMetadata stub for offline edge-case checks."""

    def __init__(
        self,
        *,
        license_expression: str | None = None,
        license_header: str | None = None,
        classifiers: list[str] | None = None,
    ) -> None:
        self._values: dict[str, str] = {}
        if license_expression is not None:
            self._values["License-Expression"] = license_expression
        if license_header is not None:
            self._values["License"] = license_header
        self._classifiers = list(classifiers or [])

    def __contains__(self, name: str) -> bool:
        return name in self._values

    def __getitem__(self, name: str) -> str:
        return self._values[name]

    def get(self, name: str, default: str | None = None) -> str | None:
        return self._values.get(name, default)

    def get_all(self, name: str, failobj: Any = None) -> list[str]:
        if name == "Classifier":
            return list(self._classifiers)
        if name in self._values:
            return [self._values[name]]
        return [] if failobj is None else failobj


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state."""
    return {}


@scenario(
    _FEATURE_FILE,
    "Generating SPDX 2.3 SBOM from uv.lock includes full transitive closure of "
    "runtime and test dependencies",
)
def test_generating_spdx_sbom_transitive_closure() -> None:
    """Scenario 1: Transitive closure of runtime and dev/test/lint/audit dependencies."""


@scenario(
    _FEATURE_FILE,
    "SBOM packages include real pinned versions, SHA-256 checksums, PURLs, "
    "and SPDX license identifiers",
)
def test_sbom_packages_include_versions_checksums_purls_and_licenses() -> None:
    """Scenario 2: Pinned versions, SHA-256 digests, PURLs, and SPDX licenses."""


@given("an SPDXSBOMGenerator configured with the repository pyproject.toml and uv.lock")
def given_sbom_generator_configured_with_repo(context: dict[str, Any]) -> None:
    context["generator"] = SPDXSBOMGenerator(project_root=_REPO_ROOT)


@given("an SPDX 2.3 SBOM generated from uv.lock and installed package metadata")
def given_generated_sbom_from_repo(context: dict[str, Any]) -> None:
    generator = SPDXSBOMGenerator(project_root=_REPO_ROOT)
    context["generator"] = generator
    context["sbom"] = generator.generate_spdx_sbom(project_name="notebookbridge")


@when(parsers.parse('generating an SPDX 2.3 SBOM for project "{project_name}"'))
def when_generating_sbom_for_project(context: dict[str, Any], project_name: str) -> None:
    generator: SPDXSBOMGenerator = context["generator"]
    context["sbom"] = generator.generate_spdx_sbom(project_name=project_name)


@when("inspecting dependency package entries such as flet, playwright, cryptography, and pytest")
def when_inspecting_dependency_entries(context: dict[str, Any]) -> None:
    sbom: dict[str, Any] = context["sbom"]
    packages = sbom.get("packages", [])
    context["by_name"] = {_norm(str(pkg.get("name", ""))): pkg for pkg in packages}
    lock_data = tomllib.loads((_REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    lock_versions: dict[str, set[str]] = {}
    lock_hashes: dict[tuple[str, str], str] = {}
    for entry in lock_data.get("package", []):
        pkg_norm = _norm(str(entry["name"]))
        ver = str(entry["version"])
        lock_versions.setdefault(pkg_norm, set()).add(ver)
        wheels = entry.get("wheels") or []
        sdist = entry.get("sdist") or {}
        raw_hash = ""
        if wheels and isinstance(wheels[0], dict):
            raw_hash = str(wheels[0].get("hash", ""))
        if not raw_hash and isinstance(sdist, dict):
            raw_hash = str(sdist.get("hash", ""))
        if raw_hash.startswith("sha256:"):
            lock_hashes[(pkg_norm, ver)] = raw_hash.split(":", 1)[1]
    context["lock_versions"] = lock_versions
    context["lock_hashes"] = lock_hashes


@then(
    "the packages list should contain the full transitive closure of runtime and "
    "dev/test/lint/audit dependencies with DEPENDS_ON and TEST_DEPENDENCY_OF relationships"
)
def then_packages_contain_transitive_closure(context: dict[str, Any]) -> None:
    sbom: dict[str, Any] = context["sbom"]
    packages: list[dict[str, Any]] = sbom["packages"]
    relationships: list[dict[str, Any]] = sbom["relationships"]

    assert len(packages) > 30
    names = {_norm(str(pkg["name"])) for pkg in packages}
    expected_runtime = {
        "notebookbridge",
        "flet",
        "playwright",
        "cryptography",
        "fastapi",
        "uvicorn",
        "trafilatura",
        "pillow",
    }
    expected_transitive_and_dev = {
        "pytest",
        "pytest-bdd",
        "starlette",
        "pydantic",
        "ruff",
        "ty",
        "bandit",
        "pip-audit",
        "soupsieve",
    }
    assert expected_runtime <= names
    assert expected_transitive_and_dev <= names

    spdx_ids = [str(pkg["SPDXID"]) for pkg in packages]
    assert len(spdx_ids) == len(set(spdx_ids))
    for spdx_id in spdx_ids:
        assert _SPDX_ID_PATTERN.match(spdx_id), f"Invalid SPDXID: {spdx_id}"

    soupsieve_entries = [pkg for pkg in packages if _norm(str(pkg["name"])) == "soupsieve"]
    assert len(soupsieve_entries) == 2
    assert len({pkg["SPDXID"] for pkg in soupsieve_entries}) == 2

    valid_elements = {"SPDXRef-DOCUMENT", *spdx_ids}
    for rel in relationships:
        assert rel["spdxElementId"] in valid_elements
        assert rel["relatedSpdxElement"] in valid_elements

    root_id = "SPDXRef-Package-notebookbridge"
    assert {
        "spdxElementId": "SPDXRef-DOCUMENT",
        "relationshipType": "DESCRIBES",
        "relatedSpdxElement": root_id,
    } in relationships

    depends_on_from_root = {
        rel["relatedSpdxElement"]
        for rel in relationships
        if rel["spdxElementId"] == root_id and rel["relationshipType"] == "DEPENDS_ON"
    }
    assert "SPDXRef-Package-flet" in depends_on_from_root
    assert "SPDXRef-Package-fastapi" in depends_on_from_root

    test_dep_sources = {
        rel["spdxElementId"]
        for rel in relationships
        if rel["relatedSpdxElement"] == root_id and rel["relationshipType"] == "TEST_DEPENDENCY_OF"
    }
    assert "SPDXRef-Package-pytest" in test_dep_sources
    assert "SPDXRef-Package-pytest-bdd" in test_dep_sources
    assert "SPDXRef-Package-ruff" in test_dep_sources
    assert "SPDXRef-Package-bandit" in test_dep_sources

    inter_pkg_edges = {
        (rel["spdxElementId"], rel["relatedSpdxElement"])
        for rel in relationships
        if rel["spdxElementId"] != root_id and rel["relationshipType"] == "DEPENDS_ON"
    }
    assert ("SPDXRef-Package-fastapi", "SPDXRef-Package-starlette") in inter_pkg_edges


@then(
    "every dependency entry should contain its real locked version, 64-char SHA-256 checksum, "
    "pkg:pypi PURL externalRef, and SPDX license string"
)
def then_dependency_entries_have_metadata(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sbom: dict[str, Any] = context["sbom"]
    packages: list[dict[str, Any]] = sbom["packages"]
    lock_versions: dict[str, set[str]] = context["lock_versions"]
    lock_hashes: dict[tuple[str, str], str] = context["lock_hashes"]
    by_name: dict[str, dict[str, Any]] = context["by_name"]

    dep_packages = [pkg for pkg in packages if _norm(str(pkg["name"])) != "notebookbridge"]
    assert len(dep_packages) > 30

    for pkg in dep_packages:
        pkg_norm = _norm(str(pkg["name"]))
        version = str(pkg["versionInfo"])
        assert pkg_norm in lock_versions
        assert version in lock_versions[pkg_norm]

        checksums = pkg.get("checksums", [])
        assert checksums
        sha256_entry = next((c for c in checksums if c.get("algorithm") == "SHA256"), None)
        assert sha256_entry is not None
        digest = str(sha256_entry["checksumValue"])
        assert _SHA256_HEX_PATTERN.match(digest)
        assert digest not in _FAKE_CHECKSUMS
        if (pkg_norm, version) in lock_hashes:
            assert digest == lock_hashes[(pkg_norm, version)]

        ext_refs = pkg.get("externalRefs", [])
        expected_purl = f"pkg:pypi/{pkg_norm}@{version}"
        assert any(
            ref.get("referenceCategory") == "PACKAGE-MANAGER"
            and ref.get("referenceType") == "purl"
            and ref.get("referenceLocator") == expected_purl
            for ref in ext_refs
        )

        concluded = pkg.get("licenseConcluded")
        declared = pkg.get("licenseDeclared")
        assert isinstance(concluded, str)
        assert concluded
        assert isinstance(declared, str)
        assert declared

    for required_pkg in ("flet", "playwright", "cryptography", "pytest"):
        assert required_pkg in by_name
        assert by_name[required_pkg]["licenseConcluded"] != "NOASSERTION"

    # Synthetic edge-case check: PackageNotFoundError, verbose non-SPDX License header,
    # License-Expression priority, and OSI Classifier mapping.
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = [\n'
        '  "missing-win-pkg>=1.0",\n  "verbose-license-pkg>=1.0",\n'
        '  "osi-bsd-pkg>=1.0",\n  "osi-mpl-pkg>=1.0",\n  "osi-isc-pkg>=1.0",\n]\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text(
        'version = 1\n\n[[package]]\nname = "demo"\nversion = "0.1.0"\n'
        'source = { editable = "." }\n'
        "dependencies = [\n"
        '  { name = "missing-win-pkg" },\n'
        '  { name = "verbose-license-pkg" },\n'
        '  { name = "osi-bsd-pkg" },\n'
        '  { name = "osi-mpl-pkg" },\n'
        '  { name = "osi-isc-pkg" },\n'
        "]\n\n"
        '[[package]]\nname = "missing-win-pkg"\nversion = "1.0.0"\n'
        f'wheels = [{{ url = "https://example.invalid/a.whl", hash = "sha256:{"a" * 64}" }}]\n\n'
        '[[package]]\nname = "verbose-license-pkg"\nversion = "2.0.0"\n'
        f'sdist = {{ url = "https://example.invalid/b.tar.gz", hash = "sha256:{"b" * 64}" }}\n\n'
        '[[package]]\nname = "osi-bsd-pkg"\nversion = "1.2.3"\n'
        f'wheels = [{{ url = "https://example.invalid/c.whl", hash = "sha256:{"c" * 64}" }}]\n\n'
        '[[package]]\nname = "osi-mpl-pkg"\nversion = "1.2.4"\n'
        f'wheels = [{{ url = "https://example.invalid/d.whl", hash = "sha256:{"d" * 64}" }}]\n\n'
        '[[package]]\nname = "osi-isc-pkg"\nversion = "1.2.5"\n'
        f'wheels = [{{ url = "https://example.invalid/e.whl", hash = "sha256:{"e" * 64}" }}]\n',
        encoding="utf-8",
    )

    def _fake_metadata(pkg_name: str) -> Any:
        normed = _norm(pkg_name)
        if normed == "missing-win-pkg":
            raise importlib.metadata.PackageNotFoundError(pkg_name)
        if normed == "verbose-license-pkg":
            return _FakeMetadata(
                license_header=(
                    "Custom Proprietary Notice\nAll rights reserved across territories."
                )
            )
        if normed == "osi-bsd-pkg":
            return _FakeMetadata(classifiers=["License :: OSI Approved :: BSD License"])
        if normed == "osi-mpl-pkg":
            return _FakeMetadata(
                classifiers=["License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)"]
            )
        if normed == "osi-isc-pkg":
            return _FakeMetadata(classifiers=["License :: OSI Approved :: ISC License (ISCL)"])
        raise importlib.metadata.PackageNotFoundError(pkg_name)

    monkeypatch.setattr(importlib.metadata, "metadata", _fake_metadata)
    synthetic_sbom = SPDXSBOMGenerator(project_root=tmp_path).generate_spdx_sbom(
        project_name="demo",
    )
    synthetic_by_name = {_norm(str(p["name"])): p for p in synthetic_sbom["packages"]}
    assert synthetic_by_name["missing-win-pkg"]["licenseConcluded"] == "NOASSERTION"
    assert synthetic_by_name["verbose-license-pkg"]["licenseConcluded"] == "NOASSERTION"
    assert synthetic_by_name["osi-bsd-pkg"]["licenseConcluded"] == "BSD-3-Clause"
    assert synthetic_by_name["osi-mpl-pkg"]["licenseConcluded"] == "MPL-2.0"
    assert synthetic_by_name["osi-isc-pkg"]["licenseConcluded"] == "ISC"
    assert synthetic_by_name["verbose-license-pkg"]["checksums"][0]["checksumValue"] == "b" * 64
