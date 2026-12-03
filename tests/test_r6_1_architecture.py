"""R6-1:架構圖 2D/3D 的英文、同名檔案、數字一致、圖例不擋住內容。"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAN = re.compile(r"[一-鿿]")


def _node(path: str) -> dict:
    return {"id": path, "label": path.rsplit("/", 1)[-1].removesuffix(".py"), "path": path}


def test_same_named_boxes_get_their_parent_folder():
    from codereview.desktop.insights import add_folder_hints

    nodes = [_node(p) for p in ("src/a/util.py", "src/b/util.py", "web/x/smoke.py", "pkg/x/smoke.py",
                                "main.py", "src/main.py", "src/only.py")]
    add_folder_hints(nodes)
    folders = {n["path"]: n["folder"] for n in nodes}
    assert folders["src/a/util.py"] == "a" and folders["src/b/util.py"] == "b"
    # 上一層一樣(都是 x)時再往上加一層
    assert folders["web/x/smoke.py"] == "web/x" and folders["pkg/x/smoke.py"] == "pkg/x"
    # 在專案根目錄的用 /
    assert folders["main.py"] == "/" and folders["src/main.py"] == "src"
    # 沒撞名的不加
    assert folders["src/only.py"] == ""


def test_layout_graph_marks_collisions():
    from codereview.desktop.insights import layout_graph

    graph = {"nodes": [{"data": {"id": m, "label": "util", "path": m.replace(".", "/") + ".py", "parent": "pkg:x"}}
                       for m in ("app.util", "web.util")]
             + [{"data": {"id": "app.main", "label": "main", "path": "app/main.py", "parent": "pkg:app"}}],
             "edges": [{"data": {"source": "app.main", "target": "app.util"}}]}
    out = layout_graph(graph, [], [])
    folders = {n["id"]: n["folder"] for n in out["nodes"]}
    assert folders == {"app.util": "app", "web.util": "web", "app.main": ""}


def test_network_counts_add_up(monkeypatch):
    """3D 網狀圖:畫出來的 + 沒畫的 = 全部(有內容的檔案),只有一條選的規則(行數最多的先畫)。"""
    from codereview.desktop import neuro

    monkeypatch.setattr(neuro, "MAX_NODES", 5)
    files = [{"path": f"f{i}.py", "loc": 10 + i, "language": "Python"} for i in range(12)]
    files += [{"path": "empty.py", "loc": 0, "language": "Python"}]
    layout = neuro.brain_layout(files)
    assert layout["total"] == 12                      # 空檔案不算
    assert len(layout["nodes"]) + layout["hidden"] == layout["total"]
    assert {n["path"] for n in layout["nodes"]} == {f"f{i}.py" for i in range(7, 12)}
    assert neuro.brain_layout([])["total"] == 0


def test_architecture_limits_are_translated():
    from codereview.desktop.sentences import units_text
    from codereview.graph import units

    sentences = units._limits("event_driven", True)
    assert len(sentences) == 3
    for text in sentences:
        english = units_text(text, "en")
        assert english != text and not HAN.search(english), text
        assert units_text(text, "zh_TW") == text
    signals = ["找到 2 個有建置或部署設定的資料夾:api、web", "3 個檔案用到訊息佇列:a.py、b.py、c.py…",
               "docker-compose 定義了 4 個服務。", "沒有找到 pyproject、package.json、Dockerfile 這類設定檔。"]
    for text in signals:
        assert not HAN.search(units_text(text, "en")), text
    assert units_text(signals[0], "en") == "Found 2 folder(s) with build or deployment settings: api, web"


def test_units_templates_really_exist_in_units_py():
    from codereview.desktop.notices_en import UNITS

    source = (ROOT / "src" / "codereview" / "graph" / "units.py").read_text(encoding="utf-8")
    for template in UNITS:
        for piece in template.split("{}"):
            assert piece in source, template


def test_backend_units_follow_the_interface_language(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.graph import units

    QApplication.instance() or QApplication([])
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    data = {"style": "event_driven", "styleLabel": units.STYLE_LABELS["event_driven"], "units": [],
            "signals": ["docker-compose 定義了 3 個服務。"], "limits": units._limits("event_driven", True)}
    backend._scan = {"extra": {"units": data}}
    backend.setLanguage("en")
    shown = backend.property("units")
    assert not any(HAN.search(t) for t in shown["limits"] + shown["signals"])
    backend.setLanguage("zh_TW")
    assert backend.property("units")["limits"] == data["limits"]


def test_qml_uses_consistent_counts_and_mock_is_in_sync():
    page = (ROOT / "ui" / "CodeReviewContent" / "ArchitecturePage.qml").read_text(encoding="utf-8")
    graph = (ROOT / "ui" / "CodeReviewContent" / "NeuroGraph.qml").read_text(encoding="utf-8")
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    # 3D 的摘要用網狀圖自己的數字,不用 2D 分層圖的
    assert "Backend.neuroTotal" in page and "Backend.neuroHidden" in page
    assert "property int neuroTotal" in mock and '"folder": ""' in mock
    # 同名的方塊標出資料夾;圖例底下留空間
    assert "modelData.folder" in page and "legendSpace" in page
    # 網狀圖的圖例底板不透明;「散開」和滑桿排成一列
    legend = graph[graph.index("visible: legendColumn.visible"):graph.index("id: legendColumn")]
    assert "Constants.glass" not in legend and "Constants.card" in legend
    assert "id: spreadRow" in graph


def test_new_strings_have_english():
    english = json.loads((ROOT / "ui" / "i18n" / "en.json").read_text(encoding="utf-8"))
    for text in ("%1 個有內容的檔案(含設定檔與文件),畫出行數最多的 %2 個", "畫出 %1 / %2 個檔案,%3 條依賴",
                 "3D 網狀圖:共 %1 個有內容的檔案(含設定檔與文件),只畫出行數最多的 %2 個,另外 %3 個沒有畫出來。",
                 "2D 分層圖只算有匯入關係的程式模組(%1 個),所以兩邊的數字不一樣。"):
        assert text in english and not HAN.search(english[text])
