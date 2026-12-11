from pathlib import Path

from notebookbridge.utils.metadata import extract_file_metadata


def test_extract_file_metadata_existing_file(tmp_path: Path):
    test_file = tmp_path / "sample.txt"
    test_file.write_text("Hello World")
    meta = extract_file_metadata(test_file)
    assert meta.filename == "sample.txt"
    assert meta.file_size > 0
    assert meta.creation_date != ""
    assert meta.modification_date != ""
    assert meta.is_local is True
    assert meta.resource_location == test_file.as_posix()
