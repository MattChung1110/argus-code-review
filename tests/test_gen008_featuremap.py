"""第 8 代第 5 輪:補測試(功能地圖:Python 塞給介面的名稱與預設值、多個行程一起讀、補上介面直接用到的函式)。"""
from __future__ import annotations

APP = '''from PySide6.QtQml import QQmlApplicationEngine
engine = QQmlApplicationEngine()
ctx = engine.rootContext()
ctx.setContextProperty("appTitle", f"Argus {1}")
ctx.setContextProperty("isAdmin", user.role == "admin")
ctx.setContextProperty("count", len(items))
ctx.setContextProperty("ratio", 0.5)
ctx.setContextProperty("enabled", not disabled)
ctx.setContextProperty("store", Store())   # 物件
ctx.setContextProperty("appTitle", "第二次不算")
'''


def test_context_names_and_defaults(tmp_path):
    from codereview.desktop import featuremap

    (tmp_path / "main.py").write_text(APP, encoding="utf-8")
    (tmp_path / "other.py").write_text("x = 1\n", encoding="utf-8")
    paths = ["main.py", "other.py", "missing.py"]
    assert featuremap.context_names(tmp_path, paths) == ["appTitle", "count", "enabled", "isAdmin", "ratio", "store"]
    assert dict(map(tuple, featuremap.context_defaults(tmp_path, paths))) == {
        "appTitle": "", "isAdmin": False, "count": 0, "ratio": 0, "enabled": False, "store": None}
    (tmp_path / "single.py").write_text('@QmlSingleton\nclass Bridge(QObject):\n    pass\n'
                                        'qmlRegisterSingletonInstance(Bridge, "App", 1, 0, "Api", api)\n', encoding="utf-8")
    names = featuremap._bridge_names(tmp_path, ["single.py", "main.py", "missing.py"])
    assert {"Backend", "Bridge", "appTitle"} <= set(names)


def test_pick_literal_skips_comparisons():
    from codereview.desktop import featuremap

    assert featuremap._pick_literal('lang === "en" ? qsTr("儲存") : "x"', 0) == "儲存"
    assert featuremap._pick_literal('mode == "dark" ? "深色" : "淺色"', 0) == "深色"
    assert featuremap._pick_literal("width + 2", 0) == ""


def test_extract_all_in_one_and_several_processes(tmp_path, monkeypatch):
    from codereview.desktop import featuremap

    paths = []
    for i in range(320):
        name = f"m{i}.py"
        (tmp_path / name).write_text(f"def f{i}():\n    return f{max(0, i - 1)}()\n", encoding="utf-8")
        paths.append(name)
    progress = []
    monkeypatch.setattr(featuremap, "_report", lambda fraction, text: progress.append(fraction))
    single = featuremap._extract_all(tmp_path, paths, workers=1)
    assert len(single) == 320 and progress[-1] == 0.7
    many = featuremap._extract_all(tmp_path, paths, workers=2)
    assert sorted(map(str, many)) == sorted(map(str, single))


def test_extract_all_falls_back_when_processes_fail(tmp_path, monkeypatch):
    import concurrent.futures

    from codereview.desktop import featuremap

    paths = []
    for i in range(300):
        (tmp_path / f"a{i}.py").write_text("x = 1\n", encoding="utf-8")
        paths.append(f"a{i}.py")

    class Broken:
        def __init__(self, *a, **k):
            raise OSError("開不了子行程")

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", Broken)
    assert len(featuremap._extract_all(tmp_path, paths, workers=4)) == 300
