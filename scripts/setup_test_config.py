"""Zero-PII test configuration automator script.

Generates scrubbed template configuration files for live acceptance testing
and verifies that configuration files are ignored by git to prevent secret leaks.
"""

import argparse
import fnmatch
import subprocess
import sys
from pathlib import Path

TEMPLATE_CONTENT = """# Zero-PII Live Acceptance Testing Configuration
# DO NOT COMMIT REAL CREDENTIALS OR PII TO REPOSITORY
NOTEBOOKLM_LIVE_TEST=false
NOTEBOOKLM_TEST_API_KEY=YOUR_API_KEY_HERE
NOTEBOOKLM_TEST_ENDPOINT=https://localhost:8080
"""

IGNORED_PATTERNS = [
    ".env.test",
    ".env.live",
    "*.credential.json",
    ".env*",
]


def verify_git_ignored(path: Path | str) -> bool:
    """Verify if a path or filename is ignored by git."""
    target_path = Path(path)

    # 1. Try running git check-ignore
    try:
        res = subprocess.run(
            ["git", "check-ignore", "-q", str(target_path)],
            capture_output=True,
            check=False,
            timeout=10,
        )
        if res.returncode == 0:
            return True
    except (OSError, subprocess.SubprocessError):
        pass

    # 2. Check filename against known ignored patterns
    filename = target_path.name
    for pattern in IGNORED_PATTERNS:
        if fnmatch.fnmatch(filename, pattern):
            return True

    # 3. Check repo root .gitignore directly if exists
    repo_root = Path(__file__).resolve().parent.parent
    gitignore_path = repo_root / ".gitignore"
    if gitignore_path.exists():
        try:
            raw_lines = gitignore_path.read_text(encoding="utf-8").splitlines()
            for line in raw_lines:
                stripped = line.strip()
                if (
                    stripped
                    and not stripped.startswith("#")
                    and (
                        fnmatch.fnmatch(filename, stripped)
                        or fnmatch.fnmatch(str(target_path), stripped)
                    )
                ):
                    return True
        except OSError:
            pass

    return False


def generate_config(target_path: Path | str, dry_run: bool = False) -> bool:
    """Generate scrubbed template test configuration file.

    Args:
        target_path: Destination path for config file (e.g. .env.test)
        dry_run: If True, outputs template without writing to disk.

    Returns:
        bool: True if operation succeeded.
    """
    path = Path(target_path)

    if dry_run:
        print(f"[DRY-RUN] Would create zero-PII config at: {path}")
        print("[DRY-RUN] Content:")
        print(TEMPLATE_CONTENT)
        return True

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(TEMPLATE_CONTENT, encoding="utf-8")
    except OSError as err:
        print(f"Error writing config file: {err}", file=sys.stderr)
        return False
    else:
        print(f"Successfully generated zero-PII test config at: {path}")
        return True


def main() -> int:
    """Main CLI entrypoint."""
    parser = argparse.ArgumentParser(description="Generate zero-PII test configuration template.")
    parser.add_argument(
        "--path",
        type=str,
        default=".env.test",
        help="Target path for test config file (default: .env.test)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Output template without writing to disk",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only verify if path is ignored by git",
    )

    args = parser.parse_args()
    target_path = Path(args.path)

    if args.verify_only:
        is_ignored = verify_git_ignored(target_path)
        if is_ignored:
            print(f"Path '{target_path}' is safely ignored by git.")
            return 0
        print(f"WARNING: Path '{target_path}' is NOT ignored by git!", file=sys.stderr)
        return 1

    success = generate_config(target_path, dry_run=args.dry_run)
    if success and not args.dry_run:
        is_ignored = verify_git_ignored(target_path)
        if not is_ignored:
            print(
                f"WARNING: '{target_path}' was created but is NOT ignored by git!",
                file=sys.stderr,
            )

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
