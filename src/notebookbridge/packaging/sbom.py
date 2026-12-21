"""SPDX 2.3 JSON Software Bill of Materials (SBOM) generator."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re
import tomllib
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from notebookbridge import __version__

_SPDX_ID_INVALID_RE = re.compile(r"[^A-Za-z0-9.-]+")
_PKG_NAME_SEP_RE = re.compile(r"[-_.]+")
_REQ_NAME_RE = re.compile(r"^\s*([A-Za-z0-9._-]+)(?:\[([^\]]+)\])?")

_OSI_CLASSIFIER_TO_SPDX: dict[str, str] = {
    "MIT License": "MIT",
    "Apache Software License": "Apache-2.0",
    "BSD License": "BSD-3-Clause",
    "Mozilla Public License 2.0": "MPL-2.0",
    "ISC License": "ISC",
    "GNU General Public License v2 (GPLv2)": "GPL-2.0-only",
    "GNU General Public License v3 (GPLv3)": "GPL-3.0-only",
    "GNU Lesser General Public License v2 (LGPLv2)": "LGPL-2.1-only",
    "GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "Python Software Foundation License": "PSF-2.0",
}

_VALID_SHORT_SPDX_IDS: frozenset[str] = frozenset(
    {
        "MIT",
        "MIT-0",
        "Apache-2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "MPL-2.0",
        "ISC",
        "CC0-1.0",
        "Unlicense",
        "GPL-2.0-only",
        "GPL-3.0-only",
        "LGPL-2.1-only",
        "LGPL-3.0-only",
        "PSF-2.0",
    }
)

_DEV_DEPENDENCY_GROUPS: tuple[str, ...] = ("dev", "test", "lint", "audit")

_EXCLUDED_SAAS_IDENTIFIERS: tuple[str, ...] = (
    "notebooklm.google.com",
    "google-notebooklm",
    "anythingllm",
    "localrag",
    "imap.gmail.com",
)


def _compile_saas_pattern(identifier: str) -> re.Pattern[str]:
    """Compile a case-insensitive regex matching raw or normalized SaaS identifiers."""
    parts = _PKG_NAME_SEP_RE.split(identifier)
    return re.compile(r"[._-]+".join(re.escape(part) for part in parts), re.IGNORECASE)


_SAAS_EXCLUSION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    _compile_saas_pattern(identifier) for identifier in _EXCLUDED_SAAS_IDENTIFIERS
)


def _matches_saas_exclusion(value: str) -> bool:
    """Return True when a package name, URL, or locator matches an excluded SaaS target."""
    return any(pattern.search(value) for pattern in _SAAS_EXCLUSION_PATTERNS)


def _is_excluded_saas_package(pkg_record: dict[str, Any]) -> bool:
    """Return True if a lockfile [[package]] record references an excluded SaaS endpoint."""
    candidates: list[str] = [str(pkg_record.get("name", ""))]
    source = pkg_record.get("source")
    if isinstance(source, dict):
        candidates.extend(str(val) for val in source.values())
    elif source is not None:
        candidates.append(str(source))

    wheels = pkg_record.get("wheels")
    if isinstance(wheels, list):
        candidates.extend(
            str(wheel["url"]) for wheel in wheels if isinstance(wheel, dict) and "url" in wheel
        )

    sdist = pkg_record.get("sdist")
    if isinstance(sdist, dict) and "url" in sdist:
        candidates.append(str(sdist["url"]))

    return any(_matches_saas_exclusion(candidate) for candidate in candidates if candidate)


def _is_excluded_saas_spdx_package(pkg_entry: dict[str, Any]) -> bool:
    """Guard SPDX package emission against excluded SaaS names, URLs, or PURLs."""
    candidates: list[str] = [
        str(pkg_entry.get("name", "")),
        str(pkg_entry.get("downloadLocation", "")),
    ]
    candidates.extend(
        str(ref.get("referenceLocator", ""))
        for ref in pkg_entry.get("externalRefs", [])
        if isinstance(ref, dict)
    )
    return any(_matches_saas_exclusion(candidate) for candidate in candidates if candidate)


@dataclass(slots=True)
class _LockIndex:
    """Indexed `uv.lock` records by `(norm_name, version)` and `norm_name`."""

    by_key: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    by_name: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    def resolve_targets(self, dep_entry: dict[str, Any]) -> list[dict[str, Any]]:
        """Resolve a lockfile dependency entry to matching `[[package]]` records."""
        dep_name = _normalize_pkg_name(str(dep_entry["name"]))
        dep_version = dep_entry.get("version")
        if isinstance(dep_version, str) and (dep_name, dep_version) in self.by_key:
            return [self.by_key[(dep_name, dep_version)]]
        return list(self.by_name.get(dep_name, []))


@dataclass(slots=True)
class _ClosureState:
    """Mutable BFS traversal state for building SPDX packages and relationships."""

    manifest_name: str
    root_spdx_id: str
    lock_index: _LockIndex
    visited_pkgs: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    spdx_ids: dict[tuple[str, str], str] = field(default_factory=dict)
    processed_extras: set[tuple[tuple[str, str], str]] = field(default_factory=set)
    queue: deque[tuple[tuple[str, str], tuple[str, ...]]] = field(default_factory=deque)
    relationships: list[dict[str, Any]] = field(default_factory=list)
    seen_edges: set[tuple[str, str, str]] = field(default_factory=set)

    def add_edge(self, src: str, rel_type: str, dst: str) -> None:
        edge = (src, rel_type, dst)
        if edge not in self.seen_edges:
            self.seen_edges.add(edge)
            self.relationships.append(
                {
                    "spdxElementId": src,
                    "relationshipType": rel_type,
                    "relatedSpdxElement": dst,
                }
            )

    def enqueue(
        self,
        pkg_record: dict[str, Any],
        extras: tuple[str, ...],
    ) -> tuple[str, str] | None:
        norm_name = _normalize_pkg_name(str(pkg_record["name"]))
        if norm_name == self.manifest_name or _is_excluded_saas_package(pkg_record):
            return None
        pkg_key = (norm_name, str(pkg_record["version"]))
        if pkg_key not in self.visited_pkgs:
            self.visited_pkgs[pkg_key] = pkg_record
            self.spdx_ids[pkg_key] = _build_package_spdx_id(
                norm_name,
                pkg_key[1],
                self.lock_index,
                self.root_spdx_id,
            )
            self.queue.append((pkg_key, extras))
        elif any((pkg_key, ex) not in self.processed_extras for ex in extras):
            self.queue.append((pkg_key, extras))
        return pkg_key


def _normalize_pkg_name(name: str) -> str:
    """Normalize a Python package name per PEP 503."""
    return _PKG_NAME_SEP_RE.sub("-", name).lower()


def _sanitize_spdx_id(raw: str) -> str:
    """Sanitize a candidate SPDXID to the allowed [A-Za-z0-9.-]+ character set."""
    return _SPDX_ID_INVALID_RE.sub("-", raw)


def _parse_requirement(req_spec: str) -> tuple[str, tuple[str, ...]]:
    """Extract normalized package name and requested extras from a PEP 508 string."""
    match = _REQ_NAME_RE.match(req_spec)
    if match is None:
        return ("", ())
    pkg_name = _normalize_pkg_name(match.group(1))
    extras_raw = match.group(2) or ""
    extras = tuple(
        _normalize_pkg_name(item.strip()) for item in extras_raw.split(",") if item.strip()
    )
    return (pkg_name, extras)


def _extract_sha256(pkg_record: dict[str, Any]) -> str:
    """Extract the SHA-256 hex digest from wheel or sdist lockfile metadata."""
    wheels = pkg_record.get("wheels")
    if isinstance(wheels, list):
        for wheel in wheels:
            if isinstance(wheel, dict):
                raw_hash = str(wheel.get("hash", ""))
                if raw_hash.startswith("sha256:"):
                    return raw_hash.split(":", 1)[1].strip()

    sdist = pkg_record.get("sdist")
    if isinstance(sdist, dict):
        raw_hash = str(sdist.get("hash", ""))
        if raw_hash.startswith("sha256:"):
            return raw_hash.split(":", 1)[1].strip()

    return "0" * 64


def _map_osi_classifiers(classifiers: list[str]) -> str:
    """Map OSI license classifiers to a canonical SPDX identifier or expression."""
    mapped: list[str] = []
    for classifier in classifiers:
        if not classifier.startswith("License :: "):
            continue
        for osi_marker, spdx_id in _OSI_CLASSIFIER_TO_SPDX.items():
            if osi_marker in classifier and spdx_id not in mapped:
                mapped.append(spdx_id)
    if len(mapped) == 1:
        return mapped[0]
    if len(mapped) > 1:
        return " OR ".join(mapped)
    return ""


def _resolve_spdx_license(pkg_name: str) -> str:
    """Resolve an SPDX license expression or identifier from installed package metadata."""
    try:
        meta = importlib.metadata.metadata(pkg_name)
    except importlib.metadata.PackageNotFoundError:
        return "NOASSERTION"

    expr_values = meta.get_all("License-Expression") or []
    if expr_values and expr_values[0].strip():
        return expr_values[0].strip()

    classifier_spdx = _map_osi_classifiers(list(meta.get_all("Classifier") or []))
    if classifier_spdx:
        return classifier_spdx

    license_values = meta.get_all("License") or []
    if license_values:
        stripped = license_values[0].strip()
        if stripped in _VALID_SHORT_SPDX_IDS:
            return stripped

    return "NOASSERTION"


def _compute_root_checksum(pyproject_path: Path, lock_path: Path) -> str:
    """Compute deterministic SHA-256 digest over repository manifest and lockfile."""
    hasher = hashlib.sha256()
    for path in (pyproject_path, lock_path):
        if path.is_file():
            hasher.update(path.read_bytes())
    return hasher.hexdigest()


def _resolve_default_project_root() -> Path:
    """Locate the repository root containing uv.lock / pyproject.toml."""
    repo_candidate = Path(__file__).resolve().parents[3]
    if (repo_candidate / "uv.lock").is_file() or (repo_candidate / "pyproject.toml").is_file():
        return repo_candidate
    cwd = Path.cwd()
    if (cwd / "uv.lock").is_file() or (cwd / "pyproject.toml").is_file():
        return cwd
    return repo_candidate


def _build_package_spdx_id(
    norm_name: str,
    pkg_version: str,
    lock_index: _LockIndex,
    root_spdx_id: str,
) -> str:
    """Build a globally unique, SPDX-compliant SPDXID for a lockfile package."""
    if len(lock_index.by_name.get(norm_name, [])) > 1:
        candidate = _sanitize_spdx_id(f"SPDXRef-Package-{norm_name}-{pkg_version}")
    else:
        candidate = _sanitize_spdx_id(f"SPDXRef-Package-{norm_name}")
    if candidate == root_spdx_id:
        candidate = _sanitize_spdx_id(f"SPDXRef-Package-{norm_name}-{pkg_version}")
    return candidate


def _extract_dep_entries_with_extras(raw_list: object) -> list[tuple[str, tuple[str, ...]]]:
    """Convert a lockfile dependency dict list into `(norm_name, extras)` tuples."""
    if not isinstance(raw_list, list):
        return []
    result: list[tuple[str, tuple[str, ...]]] = []
    for dep in raw_list:
        if isinstance(dep, dict) and "name" in dep:
            raw_extra = dep.get("extra")
            extras = (
                tuple(_normalize_pkg_name(str(ex)) for ex in raw_extra)
                if isinstance(raw_extra, list)
                else ()
            )
            result.append((_normalize_pkg_name(str(dep["name"])), extras))
    return result


def _collect_package_dep_dicts(
    state: _ClosureState,
    pkg_key: tuple[str, str],
    requested_extras: tuple[str, ...],
) -> list[dict[str, Any]]:
    """Collect base and requested-extra dependency dicts for a lockfile package."""
    pkg_record = state.lock_index.by_key[pkg_key]
    dep_entries: list[dict[str, Any]] = []

    if (pkg_key, "") not in state.processed_extras:
        state.processed_extras.add((pkg_key, ""))
        raw_deps = pkg_record.get("dependencies", [])
        if isinstance(raw_deps, list):
            dep_entries.extend(d for d in raw_deps if isinstance(d, dict) and "name" in d)

    optional_deps = pkg_record.get("optional-dependencies", {})
    if isinstance(optional_deps, dict):
        for extra_name in requested_extras:
            if (pkg_key, extra_name) in state.processed_extras:
                continue
            state.processed_extras.add((pkg_key, extra_name))
            extra_list = optional_deps.get(extra_name, [])
            if isinstance(extra_list, list):
                dep_entries.extend(d for d in extra_list if isinstance(d, dict) and "name" in d)

    return dep_entries


class SPDXSBOMGenerator:
    """Generator for SPDX 2.3 JSON Software Bill of Materials (SBOM)."""

    def __init__(
        self,
        project_name: str = "notebookbridge",
        version: str = __version__,
        project_root: Path | str | None = None,
    ) -> None:
        self.project_name = project_name
        self.version = version
        self.project_root = (
            Path(project_root).resolve()
            if project_root is not None
            else _resolve_default_project_root()
        )

    def _parse_lockfile(self, lock_path: Path) -> _LockIndex:
        """Parse uv.lock into `(norm_name, version)` and by-name indices."""
        index = _LockIndex()
        if not lock_path.is_file():
            return index

        lock_data = tomllib.loads(lock_path.read_text(encoding="utf-8"))
        for raw_pkg in lock_data.get("package", []):
            if not isinstance(raw_pkg, dict) or "name" not in raw_pkg or "version" not in raw_pkg:
                continue
            norm_name = _normalize_pkg_name(str(raw_pkg["name"]))
            pkg_version = str(raw_pkg["version"])
            index.by_key[(norm_name, pkg_version)] = raw_pkg
            index.by_name.setdefault(norm_name, []).append(raw_pkg)

        return index

    def _collect_group_roots(
        self,
        groups: dict[str, Any],
        group_name: str,
        seen_groups: set[str],
        roots: list[tuple[str, tuple[str, ...]]],
    ) -> None:
        """Recursively collect PEP 735 dependency-group package roots."""
        if group_name in seen_groups:
            return
        seen_groups.add(group_name)
        entries = groups.get(group_name)
        if not isinstance(entries, list):
            return
        for item in entries:
            if isinstance(item, str):
                parsed = _parse_requirement(item)
                if parsed[0]:
                    roots.append(parsed)
            elif isinstance(item, dict) and "include-group" in item:
                self._collect_group_roots(groups, str(item["include-group"]), seen_groups, roots)

    def _collect_roots(
        self,
        pyproject_path: Path,
        lock_index: _LockIndex,
    ) -> tuple[str, list[tuple[str, tuple[str, ...]]], list[tuple[str, tuple[str, ...]]]]:
        """Read runtime and dev/test/lint/audit root packages from pyproject.toml & uv.lock."""
        pyproject_data: dict[str, Any] = (
            tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
            if pyproject_path.is_file()
            else {}
        )
        project_tbl = pyproject_data.get("project", {})
        manifest_name = _normalize_pkg_name(str(project_tbl.get("name", self.project_name)))

        runtime_roots = [
            parsed
            for req_spec in project_tbl.get("dependencies", [])
            if isinstance(req_spec, str) and (parsed := _parse_requirement(req_spec))[0]
        ]

        dev_roots: list[tuple[str, tuple[str, ...]]] = []
        dep_groups = pyproject_data.get("dependency-groups", {})
        if isinstance(dep_groups, dict):
            seen_groups: set[str] = set()
            for group_name in _DEV_DEPENDENCY_GROUPS:
                self._collect_group_roots(dep_groups, group_name, seen_groups, dev_roots)

        root_candidates = lock_index.by_name.get(manifest_name, [])
        if root_candidates:
            root_pkg = root_candidates[0]
            if not runtime_roots:
                runtime_roots.extend(_extract_dep_entries_with_extras(root_pkg.get("dependencies")))
            lock_dev_deps = root_pkg.get("dev-dependencies", {})
            if isinstance(lock_dev_deps, dict):
                for group_name in _DEV_DEPENDENCY_GROUPS:
                    dev_roots.extend(
                        _extract_dep_entries_with_extras(lock_dev_deps.get(group_name))
                    )

        return (manifest_name, runtime_roots, dev_roots)

    def _build_dependency_package(
        self,
        pkg_record: dict[str, Any],
        spdx_id: str,
    ) -> dict[str, Any]:
        """Convert a lockfile [[package]] record into an SPDX 2.3 package entry."""
        raw_name = str(pkg_record["name"])
        norm_name = _normalize_pkg_name(raw_name)
        pkg_version = str(pkg_record["version"])
        spdx_license = _resolve_spdx_license(raw_name)
        sha256_hex = _extract_sha256(pkg_record)

        return {
            "SPDXID": spdx_id,
            "name": raw_name,
            "versionInfo": pkg_version,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": spdx_license,
            "licenseDeclared": spdx_license,
            "checksums": [
                {
                    "algorithm": "SHA256",
                    "checksumValue": sha256_hex,
                }
            ],
            "externalRefs": [
                {
                    "referenceCategory": "PACKAGE-MANAGER",
                    "referenceType": "purl",
                    "referenceLocator": f"pkg:pypi/{norm_name}@{pkg_version}",
                }
            ],
        }

    def _seed_root_edges(
        self,
        state: _ClosureState,
        roots: list[tuple[str, tuple[str, ...]]],
        *,
        is_test_group: bool,
    ) -> None:
        """Seed initial BFS queue and root dependency relationships."""
        for root_name, extras in roots:
            for target in state.lock_index.by_name.get(root_name, []):
                target_key = state.enqueue(target, extras)
                if target_key is None:
                    continue
                if is_test_group:
                    state.add_edge(
                        state.spdx_ids[target_key],
                        "TEST_DEPENDENCY_OF",
                        state.root_spdx_id,
                    )
                else:
                    state.add_edge(state.root_spdx_id, "DEPENDS_ON", state.spdx_ids[target_key])

    def _traverse_dependency_closure(
        self,
        state: _ClosureState,
        runtime_roots: list[tuple[str, tuple[str, ...]]],
        dev_roots: list[tuple[str, tuple[str, ...]]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Walk transitive runtime and dev/test closures and collect SPDX packages/edges."""
        state.add_edge("SPDXRef-DOCUMENT", "DESCRIBES", state.root_spdx_id)
        self._seed_root_edges(state, runtime_roots, is_test_group=False)
        self._seed_root_edges(state, dev_roots, is_test_group=True)

        while state.queue:
            pkg_key, requested_extras = state.queue.popleft()
            parent_spdx_id = state.spdx_ids[pkg_key]
            for dep_entry in _collect_package_dep_dicts(state, pkg_key, requested_extras):
                raw_extra = dep_entry.get("extra")
                dep_extras = (
                    tuple(_normalize_pkg_name(str(ex)) for ex in raw_extra)
                    if isinstance(raw_extra, list)
                    else ()
                )
                for target in state.lock_index.resolve_targets(dep_entry):
                    target_key = state.enqueue(target, dep_extras)
                    if target_key is not None:
                        state.add_edge(parent_spdx_id, "DEPENDS_ON", state.spdx_ids[target_key])

        dep_packages = [
            pkg
            for key in sorted(state.visited_pkgs)
            if not _is_excluded_saas_spdx_package(
                pkg := self._build_dependency_package(state.visited_pkgs[key], state.spdx_ids[key])
            )
        ]
        return (dep_packages, state.relationships)

    def generate_spdx_sbom(
        self,
        project_name: str | None = None,
        version: str | None = None,
    ) -> dict[str, Any]:
        """Build valid SPDX 2.3 JSON structure from uv.lock and pyproject.toml.

        Args:
            project_name: Optional override for project/document name.
                Defaults to ``self.project_name`` when ``None``.
            version: Optional override for project version string.
                Defaults to ``self.version`` when ``None``.

        Returns:
            Dictionary matching SPDX 2.3 JSON schema structure.
        """
        p_name = self.project_name if project_name is None else project_name
        p_version = self.version if version is None else version

        doc_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{p_name}-{p_version}"))
        doc_namespace = f"https://spdx.org/spdxdocs/{p_name}-{p_version}-{doc_uuid}"
        created_time = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        root_spdx_id = _sanitize_spdx_id(f"SPDXRef-Package-{p_name}")
        pyproject_path = self.project_root / "pyproject.toml"
        lock_path = self.project_root / "uv.lock"

        lock_index = self._parse_lockfile(lock_path)
        manifest_name, runtime_roots, dev_roots = self._collect_roots(pyproject_path, lock_index)

        root_package: dict[str, Any] = {
            "SPDXID": root_spdx_id,
            "name": p_name,
            "versionInfo": p_version,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "MIT",
            "licenseDeclared": "MIT",
            "checksums": [
                {
                    "algorithm": "SHA256",
                    "checksumValue": _compute_root_checksum(pyproject_path, lock_path),
                }
            ],
        }

        state = _ClosureState(
            manifest_name=manifest_name,
            root_spdx_id=root_spdx_id,
            lock_index=lock_index,
        )
        dep_packages, relationships = self._traverse_dependency_closure(
            state=state,
            runtime_roots=runtime_roots,
            dev_roots=dev_roots,
        )

        return {
            "spdxVersion": "SPDX-2.3",
            "dataLicense": "CC0-1.0",
            "SPDXID": "SPDXRef-DOCUMENT",
            "name": f"{p_name}-{p_version}",
            "documentNamespace": doc_namespace,
            "creationInfo": {
                "created": created_time,
                "creators": [
                    f"Tool: NotebookBridge SPDXSBOMGenerator-{p_version}",
                    f"Organization: {p_name}",
                ],
            },
            "packages": [root_package, *dep_packages],
            "relationships": relationships,
        }

    def export_sbom_json(
        self,
        output_path: Path,
        project_name: str | None = None,
        version: str | None = None,
    ) -> Path:
        """Export SPDX 2.3 JSON SBOM formatted with indent 2 to output_path.

        Args:
            output_path: Output file path.
            project_name: Optional override for project name.
                Defaults to ``self.project_name`` when ``None``.
            version: Optional override for project version string.
                Defaults to ``self.version`` when ``None``.

        Returns:
            Path object pointing to created JSON file.
        """
        path = Path(output_path)
        if path.parent:
            path.parent.mkdir(parents=True, exist_ok=True)

        data = self.generate_spdx_sbom(project_name=project_name, version=version)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return path
