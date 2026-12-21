#!/usr/bin/env python3
"""Automated version synchronization, SemVer 2.0.0 audit, and active docs verification tool."""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

SEMVER_2_0_0_REGEX = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$",
    re.ASCII,
)

SEMVER_INLINE_PATTERN = r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?"

EXPECTED_CHANGELOG_MILESTONES = (
    "1.0.0",
    "1.1.0",
    "1.2.0",
    "1.3.0",
    "1.4.0",
    "2.0.0",
    "2.1.0",
    "2.2.0",
    "2.3.0",
    "2.4.0",
    "2.5.0",
    "2.6.0",
    "2.7.0",
    "2.8.0",
    "2.9.0",
    "3.0.0",
    "3.1.0",
    "3.2.0",
    "3.3.0",
)

PHANTOM_CLI_COMMANDS = (
    "notebooklm sync",
    "notebooklm test auth",
    "notebooklm test",
    "notebooklm export-diagnostics",
    "notebooklm gui",
    "notebooklm-gui",
    "notebooklm-ingest",
    "uv run notebooklm",
    "notebookbridge ingest",
    "notebookbridge doctor",
    "notebookbridge export-diagnostics",
)


def validate_semver(version: str) -> bool:
    """Validate that a version string strictly conforms to SemVer 2.0.0."""
    return bool(SEMVER_2_0_0_REGEX.fullmatch(version))


def get_canonical_version() -> str:
    """Read the canonical version string from pyproject.toml."""
    pyproject_path = ROOT_DIR / "pyproject.toml"
    content = pyproject_path.read_text(encoding="utf-8")
    match = re.search(r'version\s*=\s*"([^"]+)"', content)
    if not match:
        msg = "Could not find version in pyproject.toml"
        raise ValueError(msg)
    return match.group(1)


def _strip_code_segments(markdown_text: str) -> str:
    without_fences = re.sub(r"```.*?```", "", markdown_text, flags=re.DOTALL)
    return re.sub(r"`[^`\n]+`", "CODE", without_fences)


def _audit_active_docs() -> list[str]:
    """Audit active docs (explicitly excluding CHANGELOG.md) for phantom CLI & broken links."""
    errors: list[str] = []
    active_docs = [
        ROOT_DIR / "README.md",
        ROOT_DIR / "docs" / "QUICKSTART_GUI.md",
        ROOT_DIR / "docs" / "QUICKSTART_CLI.md",
        ROOT_DIR / "docs" / "USER_GUIDE.md",
        ROOT_DIR / "docs" / "ACCEPTANCE_TESTING.md",
    ]
    arch_dir = ROOT_DIR / "docs" / "architecture"
    if arch_dir.exists():
        active_docs.extend(sorted(arch_dir.glob("*.md")))

    for doc_path in active_docs:
        if not doc_path.exists() or doc_path.name == "CHANGELOG.md":
            continue
        rel_doc = doc_path.relative_to(ROOT_DIR)
        text = doc_path.read_text(encoding="utf-8")
        lowered = text.lower()

        errors.extend(
            f"Phantom CLI command '{phantom}' found in active doc {rel_doc}"
            for phantom in PHANTOM_CLI_COMMANDS
            if re.search(rf"(?<![a-z0-9_-]){re.escape(phantom)}(?![a-z0-9_-])", lowered)
        )

        cleaned = _strip_code_segments(text)
        for target in re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", cleaned):
            target_stripped = target.strip()
            if not target_stripped or target_stripped.startswith(
                ("http://", "https://", "mailto:", "#")
            ):
                continue
            path_part = target_stripped.split("#", 1)[0].strip()
            if not path_part:
                continue
            resolved = Path(os.path.normpath(doc_path.parent / path_part))
            if not resolved.exists():
                errors.append(f"Broken relative file hyperlink in {rel_doc}: '{target_stripped}'")

    return errors


def _audit_affinity_headings() -> list[str]:
    """Verify affinity-organized section headings exist in README.md and docs/USER_GUIDE.md."""
    errors: list[str] = []
    required_headings = [
        (
            ROOT_DIR / "README.md",
            r"^##\s+.*Workflows by Functional Affinity",
            "Workflows by Functional Affinity",
        ),
        (
            ROOT_DIR / "README.md",
            r"^##\s+.*3rd-Party Dependencies & Consuming Target Tools",
            "3rd-Party Dependencies & Consuming Target Tools",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            r"^##\s+3rd-Party Dependencies & Consuming Target Tools",
            "3rd-Party Dependencies & Consuming Target Tools",
        ),
    ]
    for filepath, pattern, label in required_headings:
        if not filepath.exists():
            continue
        text = filepath.read_text(encoding="utf-8")
        if not re.search(pattern, text, flags=re.MULTILINE):
            rel = filepath.relative_to(ROOT_DIR)
            errors.append(f"Missing affinity heading '{label}' in {rel}")
    return errors


def audit_or_sync_versions(version: str, apply_fixes: bool = False) -> list[str]:
    """Audit or update version strings across repository documentation, code, specs, and tests."""
    errors: list[str] = []

    if not validate_semver(version):
        errors.append(f"Invalid SemVer 2.0.0 version string: '{version}'")
        return errors

    # File targets and regex replacements for version synchronization
    targets = [
        (
            ROOT_DIR / "src" / "notebookbridge" / "__init__.py",
            r'__version__\s*=\s*"[^"]+"',
            f'__version__ = "{version}"',
        ),
        (
            ROOT_DIR / "packaging" / "notebookbridge-rpm.spec",
            rf"Version:\s*{SEMVER_INLINE_PATTERN}",
            f"Version:        {version}",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            r'DEFAULT_TAG\s*=\s*"v[^"]+"',
            f'DEFAULT_TAG = "v{version}"',
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            rf"NotebookBridge-Package-Verifier/{SEMVER_INLINE_PATTERN}",
            f"NotebookBridge-Package-Verifier/{version}",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            rf"notebookbridge_{SEMVER_INLINE_PATTERN}-1_all\.deb",
            f"notebookbridge_{version}-1_all.deb",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-1\.x86_64\.rpm",
            f"notebookbridge-{version}-1.x86_64.rpm",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-py3-none-any\.whl",
            f"notebookbridge-{version}-py3-none-any.whl",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}\.tar\.gz",
            f"notebookbridge-{version}.tar.gz",
        ),
        (
            ROOT_DIR / "tests" / "step_defs" / "packaging_ci" / "test_packaging_ci_version_bdd.py",
            r'__version__\s*==\s*"[^"]+"',
            f'__version__ == "{version}"',
        ),
        (
            ROOT_DIR / "tests" / "step_defs" / "packaging_ci" / "test_packaging_ci_version_bdd.py",
            rf"synchronized to {SEMVER_INLINE_PATTERN}",
            f"synchronized to {version}",
        ),
        (
            ROOT_DIR / "tests" / "features" / "packaging_ci" / "packaging_ci_version_bdd.feature",
            rf"synchronized to {SEMVER_INLINE_PATTERN}",
            f"synchronized to {version}",
        ),
        (
            ROOT_DIR / "tests" / "features" / "packaging_ci" / "packaging_ci_version_bdd.feature",
            rf'synchronized version "{SEMVER_INLINE_PATTERN}"',
            f'synchronized version "{version}"',
        ),
        (
            ROOT_DIR / "tests" / "features" / "monitoring_diagnostics" / "web_dashboard.feature",
            rf'version "{SEMVER_INLINE_PATTERN}"',
            f'version "{version}"',
        ),
        (
            ROOT_DIR / "README.md",
            rf"version-{SEMVER_INLINE_PATTERN}-blue",
            f"version-{version}-blue",
        ),
        (
            ROOT_DIR / "README.md",
            rf"Key Features \(v{SEMVER_INLINE_PATTERN}\)",
            f"Key Features (v{version})",
        ),
        (
            ROOT_DIR / "README.md",
            r"#-key-features-v[0-9a-z-]+",
            f"#-key-features-v{re.sub(r'[^0-9a-z_-]', '', version.lower())}",
        ),
        (
            ROOT_DIR / "README.md",
            rf"Changelog \(v{SEMVER_INLINE_PATTERN}\)",
            f"Changelog (v{version})",
        ),
        (
            ROOT_DIR / "README.md",
            r"#-changelog-v[0-9a-z-]+",
            f"#-changelog-v{re.sub(r'[^0-9a-z_-]', '', version.lower())}",
        ),
        (
            ROOT_DIR / "README.md",
            rf"notebookbridge_{SEMVER_INLINE_PATTERN}-1_all\.deb",
            f"notebookbridge_{version}-1_all.deb",
        ),
        (
            ROOT_DIR / "README.md",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-1\.x86_64\.rpm",
            f"notebookbridge-{version}-1.x86_64.rpm",
        ),
        (
            ROOT_DIR / "README.md",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-py3-none-any\.whl",
            f"notebookbridge-{version}-py3-none-any.whl",
        ),
        (
            ROOT_DIR / "README.md",
            rf"--tag v{SEMVER_INLINE_PATTERN}",
            f"--tag v{version}",
        ),
        (
            ROOT_DIR / "README.md",
            rf"latest v{SEMVER_INLINE_PATTERN} executable",
            f"latest v{version} executable",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            rf"\(v{SEMVER_INLINE_PATTERN}\)",
            f"(v{version})",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            r"#overview--core-v[0-9a-z-]+-capabilities",
            f"#overview--core-v{re.sub(r'[^0-9a-z_-]', '', version.lower())}-capabilities",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            rf"Overview & Core v{SEMVER_INLINE_PATTERN} Capabilities",
            f"Overview & Core v{version} Capabilities",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            rf"Software Factory v{SEMVER_INLINE_PATTERN}!",
            f"Software Factory v{version}!",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            rf"notebookbridge_{SEMVER_INLINE_PATTERN}-1_all\.deb",
            f"notebookbridge_{version}-1_all.deb",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-1\.x86_64\.rpm",
            f"notebookbridge-{version}-1.x86_64.rpm",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-py3-none-any\.whl",
            f"notebookbridge-{version}-py3-none-any.whl",
        ),
        (
            ROOT_DIR / "docs" / "ACCEPTANCE_TESTING.md",
            rf"notebookbridge_{SEMVER_INLINE_PATTERN}-1_all\.deb",
            f"notebookbridge_{version}-1_all.deb",
        ),
        (
            ROOT_DIR / "docs" / "ACCEPTANCE_TESTING.md",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-1\.x86_64\.rpm",
            f"notebookbridge-{version}-1.x86_64.rpm",
        ),
        (
            ROOT_DIR / "docs" / "ACCEPTANCE_TESTING.md",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-py3-none-any\.whl",
            f"notebookbridge-{version}-py3-none-any.whl",
        ),
        (
            ROOT_DIR / "docs" / "ACCEPTANCE_TESTING.md",
            rf"--tag v{SEMVER_INLINE_PATTERN}",
            f"--tag v{version}",
        ),
        (
            ROOT_DIR / "docs" / "QUICKSTART_GUI.md",
            rf"notebookbridge_{SEMVER_INLINE_PATTERN}-1_all\.deb",
            f"notebookbridge_{version}-1_all.deb",
        ),
        (
            ROOT_DIR / "docs" / "QUICKSTART_GUI.md",
            rf"notebookbridge-{SEMVER_INLINE_PATTERN}-1\.x86_64\.rpm",
            f"notebookbridge-{version}-1.x86_64.rpm",
        ),
    ]

    for filepath, pattern, replacement in targets:
        if not filepath.exists():
            errors.append(f"Target file missing: {filepath.relative_to(ROOT_DIR)}")
            continue

        text = filepath.read_text(encoding="utf-8")
        rel_path = filepath.relative_to(ROOT_DIR)
        if not re.search(pattern, text):
            errors.append(f"Version pattern mismatch in {rel_path} (expected '{replacement}')")
            continue

        new_text = re.sub(pattern, replacement, text)
        if new_text != text:
            if apply_fixes:
                filepath.write_text(new_text, encoding="utf-8")
                print(f"Updated {rel_path} -> {version}")
            else:
                errors.append(f"Out-of-sync version reference in {rel_path}")

    # Verify CHANGELOG.md milestone completeness + canonical version section
    changelog_path = ROOT_DIR / "CHANGELOG.md"
    if not changelog_path.exists():
        errors.append("Target file missing: CHANGELOG.md")
    else:
        changelog_text = changelog_path.read_text(encoding="utf-8")
        expected_releases = dict.fromkeys([*EXPECTED_CHANGELOG_MILESTONES, version])
        for release_ver in expected_releases:
            if f"## [{release_ver}]" not in changelog_text:
                msg = f"CHANGELOG.md missing release section heading for version ## [{release_ver}]"
                errors.append(msg)

    errors.extend(_audit_affinity_headings())
    errors.extend(_audit_active_docs())

    return errors


def verify_release_tag(version: str, auto_tag: bool = False) -> bool:
    """Verify that an annotated git tag vX.Y.Z exists on HEAD, or optionally create it."""
    tag_name = f"v{version}"
    res = subprocess.run(  # nosec B607
        ["git", "tag", "-l", tag_name], capture_output=True, text=True, check=False
    )
    tag_exists = bool(res.stdout.strip())

    if not tag_exists:
        if auto_tag:
            subprocess.run(  # nosec B607
                [
                    "git",
                    "tag",
                    "-a",
                    tag_name,
                    "HEAD",
                    "-m",
                    f"release: {tag_name} release",
                ],
                check=True,
            )
            print(f"Created annotated release tag {tag_name} on HEAD.")
            return True
        msg = f"ERROR: Missing release tag {tag_name} on HEAD. Run 'git tag -a {tag_name} HEAD'"
        print(msg, file=sys.stderr)
        return False

    return True


def main() -> int:
    """Main CLI entrypoint for sync_version tool."""
    parser = argparse.ArgumentParser(
        description="Version audit, documentation sync, and release tag generator."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply version string replacements across all target files.",
    )
    parser.add_argument(
        "--tag",
        action="store_true",
        help="Ensure annotated git tag vX.Y.Z exists for the canonical version.",
    )
    args = parser.parse_args()

    version = get_canonical_version()
    print(f"Canonical project version: {version}")

    if not validate_semver(version):
        print(f"Invalid SemVer 2.0.0 canonical version: '{version}'", file=sys.stderr)
        return 1

    errors = audit_or_sync_versions(version, apply_fixes=args.apply)
    if errors:
        print("Version Audit Failures Found:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    if args.tag and not verify_release_tag(version, auto_tag=args.apply):
        return 1

    print("[OK] All version references and documentation links are synchronized!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
