"""Reusable hostile-filesystem BDD fixture corpus builder.

Generates a deterministic directory tree containing common cross-OS hazards:
- ``__MACOSX/`` archive metadata directories with nested junk entries
- ``._*`` AppleDouble sidecar files
- OneDrive / cloud-placeholder stubs (``.onedrive_placeholder`` and zero-byte stub)
- Simulated Windows reparse points / symlinks (file symlink, broken symlink,
  and directory symlink junction; gracefully omitted when OS permissions deny)
- Deeply nested long paths (>260 chars where the OS permits)
- Non-ASCII Unicode filenames (e.g., ``résumé_日本語.txt``)
- Valid control documents (``notes.md``, ``report.pdf``, ``nested/guide.md``)
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

_MINIMAL_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>\nendobj\n"
    b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
)

_DEFAULT_LONG_PATH_THRESHOLD = 265


@dataclass(frozen=True)
class HostileFsCorpus:
    """Paths to all valid and hostile artifacts generated inside a test root."""

    root: Path
    valid_md: Path
    valid_pdf: Path
    unicode_file: Path
    nested_valid_md: Path
    valid_files: tuple[Path, ...]
    macosx_dir: Path
    macosx_junk_files: tuple[Path, ...]
    appledouble_files: tuple[Path, ...]
    placeholder_files: tuple[Path, ...]
    symlink_path: Path | None = None
    broken_symlink_path: Path | None = None
    reparse_junction_path: Path | None = None
    outside_target: Path | None = None
    long_path_file: Path | None = None

    @property
    def all_junk_paths(self) -> tuple[Path, ...]:
        """Return all macOS metadata and AppleDouble junk paths."""
        return (*self.macosx_junk_files, *self.appledouble_files)


def _try_symlink(
    link_path: Path, target: Path, *, target_is_directory: bool = False
) -> Path | None:
    """Create a symlink if OS permissions permit; otherwise return None."""
    try:
        link_path.symlink_to(target, target_is_directory=target_is_directory)
    except (OSError, NotImplementedError):
        return None
    return link_path


def _try_create_long_path(root: Path, threshold: int = _DEFAULT_LONG_PATH_THRESHOLD) -> Path | None:
    """Create a nested file whose absolute path exceeds *threshold* characters when permitted."""
    segment = "deep_segment_0123456789"
    current = root / "long_paths"
    try:
        while len(str(current / "long_note.md")) <= threshold:
            current = current / segment
        current.mkdir(parents=True, exist_ok=True)
        target = current / "long_note.md"
        target.write_text(
            "---\n"
            "source_id: src-hostile-long\n"
            "title: Long Path Control\n"
            "---\n\n"
            "# Long Path Control\n\nContent inside a deep path.\n",
            encoding="utf-8",
        )
    except OSError:
        with contextlib.suppress(OSError):
            if current.exists() and not any(current.iterdir()):
                current.rmdir()
        return None
    return target


def build_hostile_fs_corpus(
    root: Path,
    *,
    include_long_path: bool = True,
    include_symlinks: bool = True,
    outside_dir: Path | None = None,
) -> HostileFsCorpus:
    """Populate *root* with a deterministic hostile-filesystem test corpus.

    Args:
        root: Directory to populate (created if absent).
        include_long_path: Attempt to create a nested file whose full path exceeds 260 chars.
        include_symlinks: Attempt to create symlinks / simulated reparse points.
        outside_dir: Optional directory outside *root* to host symlink escape targets.
            Defaults to ``root.parent / f"{root.name}_outside"``.
    """
    root.mkdir(parents=True, exist_ok=True)

    # Valid control documents
    valid_md = root / "notes.md"
    valid_md.write_text(
        "---\n"
        "source_id: src-hostile-notes\n"
        "title: Hostile FS Control Notes\n"
        "content_type: markdown\n"
        "---\n\n"
        "# Notes\n\nValid control markdown document.\n",
        encoding="utf-8",
    )
    valid_pdf = root / "report.pdf"
    valid_pdf.write_bytes(_MINIMAL_PDF)

    unicode_file = root / "résumé_日本語.txt"
    unicode_file.write_text("Valid Unicode control content: résumé 日本語.\n", encoding="utf-8")

    nested_dir = root / "nested"
    nested_dir.mkdir(parents=True, exist_ok=True)
    nested_valid_md = nested_dir / "guide.md"
    nested_valid_md.write_text(
        "---\n"
        "source_id: src-hostile-guide\n"
        "title: Nested Guide\n"
        "content_type: markdown\n"
        "---\n\n"
        "# Guide\n\nValid nested control document.\n",
        encoding="utf-8",
    )

    # __MACOSX directory with junk entries (including valid-looking filenames and .md)
    macosx_dir = root / "__MACOSX"
    macosx_nested = macosx_dir / "nested"
    macosx_nested.mkdir(parents=True, exist_ok=True)
    mac_junk_1 = macosx_dir / "._notes.md"
    mac_junk_1.write_bytes(b"\x00\x05\x16\x07AppleDoubleHeader")
    mac_junk_2 = macosx_dir / "report.pdf"
    mac_junk_2.write_bytes(_MINIMAL_PDF)
    mac_junk_3 = macosx_nested / "._guide.md"
    mac_junk_3.write_text("# Ghost macOS Metadata\n", encoding="utf-8")
    mac_junk_4 = macosx_nested / "ghost.md"
    mac_junk_4.write_text("# Ghost __MACOSX Document\n", encoding="utf-8")

    # AppleDouble sidecar files adjacent to valid files
    ad_notes = root / "._notes.md"
    ad_notes.write_bytes(b"\x00\x05\x16\x07AppleDoubleNotes")
    ad_report = root / "._report.pdf"
    ad_report.write_bytes(b"\x00\x05\x16\x07AppleDoubleReport")
    ad_nested = nested_dir / "._guide.md"
    ad_nested.write_text("# AppleDouble Nested\n", encoding="utf-8")

    # Cloud / OneDrive placeholder stubs
    onedrive_stub = root / "cloud_only.onedrive_placeholder"
    onedrive_stub.write_text("placeholder", encoding="utf-8")
    empty_stub = root / "empty_stub.md"
    empty_stub.write_bytes(b"")

    # Simulated Windows reparse points / symlinks
    symlink_path: Path | None = None
    broken_symlink_path: Path | None = None
    reparse_junction_path: Path | None = None
    outside_target: Path | None = None
    if include_symlinks:
        ext_dir = outside_dir if outside_dir is not None else root.parent / f"{root.name}_outside"
        ext_dir.mkdir(parents=True, exist_ok=True)
        outside_target = ext_dir / "secret.md"
        outside_target.write_text("# External Secret\nDo not scan.\n", encoding="utf-8")

        symlink_path = _try_symlink(root / "escape_link.md", outside_target)
        broken_symlink_path = _try_symlink(
            root / "broken_link.md", root / "does_not_exist_target.md"
        )
        reparse_junction_path = _try_symlink(
            root / "reparse_junction", ext_dir, target_is_directory=True
        )

    long_path_file = _try_create_long_path(root) if include_long_path else None

    valid_files: list[Path] = [valid_md, valid_pdf, unicode_file, nested_valid_md]
    if long_path_file is not None:
        valid_files.append(long_path_file)

    return HostileFsCorpus(
        root=root,
        valid_md=valid_md,
        valid_pdf=valid_pdf,
        unicode_file=unicode_file,
        nested_valid_md=nested_valid_md,
        valid_files=tuple(valid_files),
        macosx_dir=macosx_dir,
        macosx_junk_files=(mac_junk_1, mac_junk_2, mac_junk_3, mac_junk_4),
        appledouble_files=(ad_notes, ad_report, ad_nested),
        placeholder_files=(onedrive_stub, empty_stub),
        symlink_path=symlink_path,
        broken_symlink_path=broken_symlink_path,
        reparse_junction_path=reparse_junction_path,
        outside_target=outside_target,
        long_path_file=long_path_file,
    )
