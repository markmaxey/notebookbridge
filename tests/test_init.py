import pytest

from notebookbridge import main


def test_main(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["--help"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "usage:" in captured.out or "NotebookLM" in captured.out
