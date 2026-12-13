#!/usr/bin/env python3
"""Automated version synchronization, docs audit, and release tagging tool for NotebookBridge."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def get_canonical_version() -> str:
    """Read the canonical version string from pyproject.toml."""
    pyproject_path = ROOT_DIR / "pyproject.toml"
    content = pyproject_path.read_text(encoding="utf-8")
    match = re.search(r'version\s*=\s*"([^"]+)"', content)
    if not match:
        msg = "Could not find version in pyproject.toml"
        raise ValueError(msg)
    return match.group(1)


def audit_or_sync_versions(version: str, apply_fixes: bool = False) -> list[str]:
    """Audit or update version strings across repository documentation, code, specs, and tests."""
    errors: list[str] = []

    # File targets and regex replacements for version synchronization
    targets = [
        (
            ROOT_DIR / "src" / "notebookbridge" / "__init__.py",
            r'__version__\s*=\s*"[^"]+"',
            f'__version__ = "{version}"',
        ),
        (
            ROOT_DIR / "src" / "notebookbridge" / "gui" / "web_dashboard.py",
            r'version="[^"]+"',
            f'version="{version}"',
        ),
        (
            ROOT_DIR / "src" / "notebookbridge" / "gui" / "web_dashboard.py",
            r'"version":\s*"[^"]+"',
            f'"version": "{version}"',
        ),
        (
            ROOT_DIR / "packaging" / "notebookbridge-rpm.spec",
            r"Version:\s*[0-9\.]+",
            f"Version:        {version}",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            r'DEFAULT_TAG\s*=\s*"v[^"]+"',
            f'DEFAULT_TAG = "v{version}"',
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            r"NotebookBridge-Package-Verifier/[0-9\.]+",
            f"NotebookBridge-Package-Verifier/{version}",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            r"notebookbridge_[0-9\.]+-1_all\.deb",
            f"notebookbridge_{version}-1_all.deb",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            r"notebookbridge-[0-9\.]+-1\.x86_64\.rpm",
            f"notebookbridge-{version}-1.x86_64.rpm",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            r"notebookbridge-[0-9\.]+-py3-none-any\.whl",
            f"notebookbridge-{version}-py3-none-any.whl",
        ),
        (
            ROOT_DIR / "scripts" / "verify_published_packages.py",
            r"notebookbridge-[0-9\.]+\.tar\.gz",
            f"notebookbridge-{version}.tar.gz",
        ),
        (
            ROOT_DIR / "tests" / "test_version.py",
            r'__version__\s*==\s*"[^"]+"',
            f'__version__ == "{version}"',
        ),
        (
            ROOT_DIR / "tests" / "test_version.py",
            r"synchronized to [0-9\.]+",
            f"synchronized to {version}",
        ),
        (
            ROOT_DIR / "tests" / "features" / "34_web_dashboard.feature",
            r'version "[0-9\.]+"',
            f'version "{version}"',
        ),
        (
            ROOT_DIR / "README.md",
            r"version-[0-9\.]+-blue",
            f"version-{version}-blue",
        ),
        (
            ROOT_DIR / "README.md",
            r"Key Features \(v[0-9\.]+\)",
            f"Key Features (v{version})",
        ),
        (
            ROOT_DIR / "README.md",
            r"Changelog \(v[0-9\.]+\)",
            f"Changelog (v{version})",
        ),
        (
            ROOT_DIR / "README.md",
            r"notebookbridge_[0-9\.]+-1_all\.deb",
            f"notebookbridge_{version}-1_all.deb",
        ),
        (
            ROOT_DIR / "README.md",
            r"notebookbridge-[0-9\.]+-1\.x86_64\.rpm",
            f"notebookbridge-{version}-1.x86_64.rpm",
        ),
        (
            ROOT_DIR / "README.md",
            r"notebookbridge-[0-9\.]+-py3-none-any\.whl",
            f"notebookbridge-{version}-py3-none-any.whl",
        ),
        (
            ROOT_DIR / "README.md",
            r"--tag v[0-9\.]+",
            f"--tag v{version}",
        ),
        (
            ROOT_DIR / "README.md",
            r"latest v[0-9\.]+ executable",
            f"latest v{version} executable",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            r"\(v[0-9\.]+\)",
            f"(v{version})",
        ),
        (
            ROOT_DIR / "docs" / "USER_GUIDE.md",
            r"v[0-9\.]+ Capabilities",
            f"v{version} Capabilities",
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

    # Verify CHANGELOG.md entry exists for canonical version
    changelog_path = ROOT_DIR / "CHANGELOG.md"
    if changelog_path.exists():
        changelog_text = changelog_path.read_text(encoding="utf-8")
        if f"## [{version}]" not in changelog_text:
            msg = f"CHANGELOG.md missing release section heading for version ## [{version}]"
            errors.append(msg)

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

    errors = audit_or_sync_versions(version, apply_fixes=args.apply)
    if errors and not args.apply:
        print("Version Audit Failures Found:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    if args.tag and not verify_release_tag(version, auto_tag=args.apply):
        return 1

    print("✅ All version references and documentation links are synchronized!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
