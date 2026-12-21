"""BDD step definitions for Iteration 8 domain model and source library hardening."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    SourceDocument,
    resolve_notebook_dir,
    sanitize_notebook_slug,
)
from notebookbridge.services.source_library import SourceLibraryService, _extract_int

if TYPE_CHECKING:
    from pathlib import Path

FEATURE = "../../features/core_domain/iter8_domain_library_hardening.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE,
    "Logical content hash strips leading UTF-8 BOM and normalizes Unicode line separators",
)
def test_logical_hash_bom_and_unicode_separators() -> None:
    pass


@scenario(
    FEATURE,
    "Notebook slug sanitizes control characters and resolve_notebook_dir rejects null bytes",
)
def test_slug_control_chars_and_resolve_null_byte() -> None:
    pass


@scenario(
    FEATURE,
    "Frontmatter splitter preserves quoted and indented block scalars containing delimiter lines",
)
def test_frontmatter_delimiter_inside_scalars() -> None:
    pass


@scenario(
    FEATURE,
    "Frontmatter splitter handles BOM-prefixed, empty, non-dict, and malformed blocks safely",
)
def test_frontmatter_bom_empty_and_malformed() -> None:
    pass


@scenario(
    FEATURE,
    "write_source rejects unsafe metadata filenames with traversal, separators, "
    "null bytes, or forbidden characters",
)
def test_write_source_rejects_unsafe_filenames() -> None:
    pass


@scenario(
    FEATURE,
    "index_workspace and list_library_folders reject a regular file passed as workspace directory",
)
def test_file_as_directory_rejected() -> None:
    pass


@scenario(
    FEATURE,
    "resolve_blob_document rejects traversal hashes and _extract_int rejects booleans "
    "and non-ASCII digits",
)
def test_blob_traversal_and_extract_int() -> None:
    pass


@scenario(
    FEATURE,
    "YAML null metadata fields never coerce to the literal string None during parse or rewrite",
)
def test_yaml_null_metadata_handling() -> None:
    pass


# --- Scenario 1 ---


@given(
    "text variants differing only by leading UTF-8 BOM and U+2028 or U+2029 line separators",
)
def given_bom_and_unicode_sep_variants(ctx: dict[str, Any]) -> None:
    ctx["variants"] = [
        "line one\nline two\nline three",
        "\ufeffline one\nline two\nline three",
        "\ufeff\ufeffline one\r\nline two\rline three",
        "line one\u2028line two\u2029line three",
        "\ufeffline one\u2028line two\u2029line three  ",
    ]


@when("ContentHash.from_logical_payload hashes each variant")
def when_hash_variants(ctx: dict[str, Any]) -> None:
    ctx["hashes"] = [ContentHash.from_logical_payload(v).hash_value for v in ctx["variants"]]


@then("all variants produce the identical logical SHA-256 hash")
def then_all_hashes_equal(ctx: dict[str, Any]) -> None:
    hashes: list[str] = ctx["hashes"]
    assert len(set(hashes)) == 1


# --- Scenario 2 ---


@given("notebook names containing null bytes and ASCII control characters")
def given_control_char_names(ctx: dict[str, Any]) -> None:
    ctx["names"] = ["alpha\x00beta", "gamma\x07\x1fdelta", "ok\x7fname"]


@when("sanitize_notebook_slug and resolve_notebook_dir process those names")
def when_sanitize_and_resolve(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["slugs"] = [sanitize_notebook_slug(n) for n in ctx["names"]]
    with pytest.raises(ValidationError, match="Null byte"):
        resolve_notebook_dir(tmp_path, "alpha\x00beta")
    ctx["null_rejected"] = True


@then(
    "sanitize_notebook_slug removes control characters and resolve_notebook_dir "
    "raises ValidationError for null bytes",
)
def then_control_chars_handled(ctx: dict[str, Any]) -> None:
    for slug in ctx["slugs"]:
        assert "\x00" not in slug
        assert all(ord(ch) >= 32 and ord(ch) != 127 for ch in slug)
    assert ctx["null_rejected"] is True


# --- Scenario 3 ---


@given(
    "markdown documents with YAML double-quoted, single-quoted, and indented block scalars "
    'containing "---" or "..." lines',
)
def given_scalar_delimiter_docs(ctx: dict[str, Any]) -> None:
    ctx["dq_doc"] = '---\ntitle: "Part 1\n  ---\n  Part 2"\nsource_id: s-dq\n---\nDouble body\n'
    ctx["sq_doc"] = "---\ntitle: 'Part 1\n  ...\n  Part 2'\nsource_id: s-sq\n---\nSingle body\n"
    ctx["block_doc"] = (
        "---\nnote: |\n  Line 1\n  ---\n  Line 2\nsource_id: s-blk\n---\nBlock body\n"
    )
    ctx["inline_doc"] = '---\ntitle: "foo --- bar"\nsource_id: s-inl\n---\nInline body\n'


@when("SourceLibraryService.split_frontmatter parses each scalar document")
def when_split_scalar_docs(ctx: dict[str, Any]) -> None:
    ctx["dq_res"] = SourceLibraryService.split_frontmatter(ctx["dq_doc"])
    ctx["sq_res"] = SourceLibraryService.split_frontmatter(ctx["sq_doc"])
    ctx["block_res"] = SourceLibraryService.split_frontmatter(ctx["block_doc"])
    ctx["inline_res"] = SourceLibraryService.split_frontmatter(ctx["inline_doc"])


@then("the full frontmatter dictionary is preserved and only the markdown body follows")
def then_scalar_frontmatter_preserved(ctx: dict[str, Any]) -> None:
    dq_fm, dq_body = ctx["dq_res"]
    assert dq_fm["source_id"] == "s-dq"
    assert "---" in str(dq_fm["title"])
    assert dq_body == "Double body\n"

    sq_fm, sq_body = ctx["sq_res"]
    assert sq_fm["source_id"] == "s-sq"
    assert "..." in str(sq_fm["title"])
    assert sq_body == "Single body\n"

    blk_fm, blk_body = ctx["block_res"]
    assert blk_fm["source_id"] == "s-blk"
    assert "---" in str(blk_fm["note"])
    assert blk_body == "Block body\n"

    inl_fm, inl_body = ctx["inline_res"]
    assert inl_fm["source_id"] == "s-inl"
    assert inl_fm["title"] == "foo --- bar"
    assert inl_body == "Inline body\n"


# --- Scenario 4 ---


@given(
    "markdown documents with BOM-prefixed frontmatter, empty frontmatter, list YAML, "
    "and invalid YAML",
)
def given_edge_frontmatter_docs(ctx: dict[str, Any]) -> None:
    ctx["bom_doc"] = "\ufeff---\ntitle: BomDoc\nsource_id: s-bom\n---\nBom body\n"
    ctx["empty_tight"] = "---\n---\nTight body\n"
    ctx["empty_blank"] = "---\n\n---\nBlank body\n"
    ctx["list_doc"] = "---\n- a\n- b\n---\nList body\n"
    ctx["invalid_doc"] = "---\ntitle: [unclosed\n---\nInvalid body\n"


@when("SourceLibraryService.split_frontmatter parses each document")
def when_split_edge_docs(ctx: dict[str, Any]) -> None:
    ctx["bom_res"] = SourceLibraryService.split_frontmatter(ctx["bom_doc"])
    ctx["empty_tight_res"] = SourceLibraryService.split_frontmatter(ctx["empty_tight"])
    ctx["empty_blank_res"] = SourceLibraryService.split_frontmatter(ctx["empty_blank"])
    ctx["list_res"] = SourceLibraryService.split_frontmatter(ctx["list_doc"])
    ctx["invalid_res"] = SourceLibraryService.split_frontmatter(ctx["invalid_doc"])


@then(
    "BOM-prefixed frontmatter is parsed and empty, list, or invalid blocks return "
    "an empty dict with clean body text",
)
def then_edge_frontmatter_clean(ctx: dict[str, Any]) -> None:
    assert ctx["bom_res"] == ({"title": "BomDoc", "source_id": "s-bom"}, "Bom body\n")
    assert ctx["empty_tight_res"] == ({}, "Tight body\n")
    assert ctx["empty_blank_res"] == ({}, "Blank body\n")
    assert ctx["list_res"] == ({}, "List body\n")
    assert ctx["invalid_res"] == ({}, "Invalid body\n")


# --- Scenario 5 ---


@given("a temporary workspace and documents with unsafe metadata filenames")
def given_unsafe_filenames(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["ws"] = tmp_path / "ws"
    ctx["ws"].mkdir()
    ctx["service"] = SourceLibraryService()
    ctx["unsafe_filenames"] = [
        "../escape.md",
        "../../escape.md",
        "/etc/passwd.md",
        "sub/nested.md",
        "sub\\nested.md",
        "bad\x00name.md",
        ".",
        "..",
        "   ",
        "bad:name.md",
        "bad*name.md",
    ]


@when("SourceLibraryService.write_source attempts to save each document")
def when_write_unsafe_filenames(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    ws: Path = ctx["ws"]
    errors: list[str] = []
    for bad_name in ctx["unsafe_filenames"]:
        doc = SourceDocument(
            id="unsafe-1",
            title="Unsafe",
            content="Body",
            metadata=ContextMetadata(filename=bad_name),
        )
        with pytest.raises(ValidationError, match="Invalid source filename"):
            service.write_source(doc, ws)
        errors.append(bad_name)
    ctx["rejected"] = errors


@then("every unsafe filename raises ValidationError and writes nothing outside the workspace")
def then_unsafe_filenames_rejected(ctx: dict[str, Any], tmp_path: Path) -> None:
    assert len(ctx["rejected"]) == len(ctx["unsafe_filenames"])
    assert not (tmp_path / "escape.md").exists()
    assert list(ctx["ws"].iterdir()) == []


# --- Scenario 6 ---


@given("a regular file path and a non-existent directory path")
def given_file_and_missing_paths(ctx: dict[str, Any], tmp_path: Path) -> None:
    file_path = tmp_path / "not_a_dir.txt"
    file_path.write_text("hello", encoding="utf-8")
    ctx["file_path"] = file_path
    ctx["missing_path"] = tmp_path / "does_not_exist"
    ctx["service"] = SourceLibraryService()


@when("index_workspace and list_library_folders are called on each path")
def when_call_on_file_and_missing(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    with pytest.raises(ValidationError, match="not a directory"):
        service.index_workspace(ctx["file_path"])
    with pytest.raises(ValidationError, match="not a directory"):
        service.list_library_folders(ctx["file_path"])
    ctx["missing_entries"] = service.index_workspace(ctx["missing_path"])
    ctx["missing_folders"] = service.list_library_folders(ctx["missing_path"])


@then(
    "the regular file path raises ValidationError and the non-existent path returns an empty list",
)
def then_file_raises_missing_empty(ctx: dict[str, Any]) -> None:
    assert ctx["missing_entries"] == []
    assert ctx["missing_folders"] == []


# --- Scenario 7 ---


@given("a workspace containing a file outside the blobs directory and non-integer scalar inputs")
def given_blob_traversal_and_ints(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / ".library" / "blobs").mkdir(parents=True)
    secret_file = ws / "outside.txt"
    secret_file.write_text("secret", encoding="utf-8")
    ctx["ws"] = ws
    ctx["service"] = SourceLibraryService()
    ctx["bad_hashes"] = ["../../outside.txt", "abc", "A" * 64, "g" * 64, "a" * 63]
    ctx["bad_ints"] = [True, False, "\u00b2", "12a", None, 3.5]


@when("resolve_blob_document and _extract_int are called with those inputs")
def when_resolve_bad_blobs_and_ints(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    ctx["blob_results"] = [service.resolve_blob_document(h, ctx["ws"]) for h in ctx["bad_hashes"]]
    ctx["int_results"] = [_extract_int(v) for v in ctx["bad_ints"]]


@then("resolve_blob_document returns None and _extract_int returns 0")
def then_bad_blobs_and_ints_rejected(ctx: dict[str, Any]) -> None:
    assert all(res is None for res in ctx["blob_results"])
    assert all(res == 0 for res in ctx["int_results"])


# --- Scenario 8 ---


@given(
    "a markdown file with explicit YAML null values for title, author, origin_provider, "
    "and origin_uri",
)
def given_yaml_null_md_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    raw = (
        "---\n"
        "source_id: null-test-1\n"
        "title: null\n"
        "author: null\n"
        "origin_provider: null\n"
        "origin_uri: null\n"
        "---\n"
        "Body text.\n"
    )
    md_path = ws / "null_doc.md"
    md_path.write_text(raw, encoding="utf-8")
    ctx["ws"] = ws
    ctx["raw"] = raw
    ctx["service"] = SourceLibraryService()


@when("SourceLibraryService indexes and rewrites the source document")
def when_index_and_rewrite_null_doc(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    ws: Path = ctx["ws"]
    ctx["indexed"] = service.index_workspace(ws)
    doc = SourceDocument(
        id="",
        title="",
        content=ctx["raw"],
        metadata=ContextMetadata(filename="rewritten_null.md"),
    )
    rewritten_path = service.write_source(doc, ws)
    fm, _ = SourceLibraryService.split_frontmatter(rewritten_path.read_text(encoding="utf-8"))
    ctx["rewritten_fm"] = fm


@then("title falls back to stem or source_id and optional string fields remain empty strings")
def then_null_fields_not_literal_none(ctx: dict[str, Any]) -> None:
    entry = ctx["indexed"][0]
    assert entry.title == "null_doc"
    assert entry.author == ""
    assert entry.origin_provider == ""
    assert entry.origin_uri == ""

    fm = ctx["rewritten_fm"]
    assert fm["title"] == "null-test-1"
    assert fm["author"] == ""
    assert fm["origin_provider"] == ""
    assert fm["origin_uri"] == ""
