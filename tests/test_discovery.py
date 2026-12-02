from codereview.discovery import discover, read_text
from codereview.readonly import snapshot, verify_unchanged


def test_discover_filters_and_hashes(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("x = 1\n\n# c\n", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "b.py").write_text("y = 1")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "c.js").write_text("1")
    (tmp_path / "img.png").write_bytes(b"\x89PNG")

    files = discover(tmp_path)

    assert [f.path for f in files] == ["pkg/a.py"]
    assert files[0].language == "python"
    assert files[0].loc == 2
    assert len(files[0].sha256) == 64
    assert read_text(tmp_path, "pkg/a.py").startswith("x = 1")


def test_verify_detects_modification(tmp_path):
    p = tmp_path / "a.py"
    p.write_text("x = 1")
    before = snapshot(discover(tmp_path))
    assert verify_unchanged(tmp_path, before) == []
    p.write_text("x = 2")
    assert verify_unchanged(tmp_path, before) == ["a.py"]
