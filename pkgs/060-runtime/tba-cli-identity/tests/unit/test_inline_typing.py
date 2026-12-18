from pathlib import Path


def test_inline_typing_marker():
    root = Path(__file__).resolve().parents[2]
    assert (root / "src/tba_cli_identity/py.typed").is_file()
