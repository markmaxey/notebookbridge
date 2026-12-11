from pathlib import Path


def test_local_http_server_and_fixtures(local_http_server: str, fixtures_dir: Path) -> None:
    assert (fixtures_dir / "canary.txt").exists()
    assert (fixtures_dir / "invalid.pdf").exists()
    assert (fixtures_dir / "sample_doc.txt").exists()
    assert (fixtures_dir / "sample_page.html").exists()
    assert (fixtures_dir / "sample_bookmark.html").exists()
    assert (fixtures_dir / "empty.txt").exists()
    assert local_http_server.startswith("http://")
