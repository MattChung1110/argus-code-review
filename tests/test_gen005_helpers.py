"""第 5 代第 7–8 輪:補測試(介面截圖、功能地圖、打包後的 Python 這些模組裡的純邏輯)。"""
from __future__ import annotations

from pathlib import Path


def test_uishot_helpers(tmp_path):
    from codereview.desktop import uishot

    ui = tmp_path / "ui"
    (ui / "Content").mkdir(parents=True)
    (ui / "mock").mkdir()
    (ui / "App.qmlproject").write_text('Project { importPaths: [ "mock", "missing" ] }', encoding="utf-8")
    (ui / "Content" / "Page.qml").write_text("Item {\n    Button {\n        text: 'x'\n    }\n}\n", encoding="utf-8")
    (ui / "big.log").write_text("x", encoding="utf-8")
    (ui / ".git").mkdir()
    assert uishot.ui_root_of(tmp_path, "ui/Content/Page.qml") == ui
    assert uishot.ui_root_of(tmp_path, "loose.qml") == tmp_path
    assert [p.name for p in uishot.import_paths(ui)] == ["ui", "mock"]
    skipped = uishot.copy_ignore(str(ui), ["big.log", ".git", "Content", "App.qmlproject"])
    assert skipped == {"big.log", ".git"}
    marked = uishot.mark_controls((ui / "Content" / "Page.qml").read_text(encoding="utf-8"), [2, 99])
    assert f"Button {{ property int {uishot.MARK}: 2;" in marked
    key = uishot.cache_key(tmp_path, "ui/Content/Page.qml")
    (ui / "Content" / "Page.qml").write_text("Item {}\n", encoding="utf-8")
    assert uishot.cache_key(tmp_path, "ui/Content/Page.qml") != key
    assert uishot._folder_size(ui) > 0


def test_frozen_python_argument_checks():
    from codereview.desktop.frozen_python import looks_like_python

    assert looks_like_python(["argus", "-m", "ruff"]) and looks_like_python(["argus", "-I", "-X", "utf8", "harness.py"])
    assert looks_like_python(["argus", "-c", "print(1)"])
    assert not looks_like_python(["argus"]) and not looks_like_python(["argus", "-I"]) and not looks_like_python(["argus", "gui"])


def test_featurejob_signature_and_progress(tmp_path):
    from codereview.desktop import featurejob

    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    files = [{"path": "a.py", "language": "python"}, {"path": "b.md", "language": "markdown"},
             {"path": "gone.py", "language": "python"}]
    first = featurejob.signature(tmp_path, files, 1)
    assert first == featurejob.signature(tmp_path, files, 1) and first != featurejob.signature(tmp_path, files, 2)
    (tmp_path / "a.py").write_text("x = 22\n", encoding="utf-8")
    assert featurejob.signature(tmp_path, files, 1) != first
    cache = tmp_path / "cache.json"
    assert featurejob.read_progress(cache) == {}
    Path(str(cache) + ".progress").write_text('{"fraction": 0.5, "text": "x"}', encoding="utf-8")
    assert featurejob.read_progress(cache)["fraction"] == 0.5
    assert featurejob._workers(10) == 1 and featurejob._workers(5000) >= 1


def test_uilive_prepares_a_marked_copy(tmp_path):
    import json
    import shutil

    import pytest

    from codereview.desktop import uilive

    ui = tmp_path / "ui"
    (ui / "Content").mkdir(parents=True)
    (ui / "App.qmlproject").write_text('Project { mainFile: "Content/App.qml"\n importPaths: [] }', encoding="utf-8")
    (ui / "Content" / "App.qml").write_text("Item {\n    Button {\n    }\n}\n", encoding="utf-8")
    assert uilive.main_file(ui) == ui / "Content" / "App.qml"
    assert 'property string argusId: "a:2";' in uilive.mark_file("Item {\n    Button {\n    }\n}\n", {2: "a:2", 99: "x"})
    work, job = uilive.prepare(tmp_path, "", {"ui/Content/App.qml": [2]}, ["Backend"])
    try:
        copied = Path(job["file"]).read_text(encoding="utf-8")
        assert 'argusId: "ui/Content/App.qml:2"' in copied and job["prefix"] == "ui"
        assert json.loads((work / "job.json").read_text(encoding="utf-8"))["context"] == ["Backend"]
        assert uilive.command(work)[-1].endswith("job.json") and "PYTHONPATH" in uilive.environment()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    (ui / "App.qmlproject").write_text("Project {}", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        uilive.prepare(tmp_path, "", {}, [])
