#!/usr/bin/env python3
"""Fail if any two git-tracked paths collide on case-insensitive filesystems (APFS/NTFS)."""

from __future__ import annotations

import subprocess
import sys
from collections import defaultdict


def find_case_collisions(paths: list[str]) -> list[tuple[str, list[str]]]:
    """Return sorted (folded_path, colliding_paths) entries for case-folded duplicates."""
    buckets: dict[str, list[str]] = defaultdict(list)
    for path in paths:
        if path:
            buckets[path.casefold()].append(path)
    return sorted((key, sorted(items)) for key, items in buckets.items() if len(items) > 1)


def main() -> int:
    result = subprocess.run(
        ["git", "ls-files"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    tracked_paths = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    collisions = find_case_collisions(tracked_paths)
    if collisions:
        print("[ERROR] Case-insensitive path collisions detected:")
        for folded, paths in collisions:
            print(f"  {folded}: {paths}")
        return 1
    print(f"[OK] Checked {len(tracked_paths)} tracked paths; zero case-insensitive collisions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
