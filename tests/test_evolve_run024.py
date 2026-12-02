"""第 24 輪:資料流圖與功能地圖的建立拆開(結果不變);複雜度不能長回去。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_graph_builders_stay_below_the_complexity_limit():
    pytest.importorskip("radon")
    files = [str(ROOT / "src" / "codereview" / "desktop" / name) for name in ("flowmap.py", "featuremap.py")]
    done = subprocess.run([sys.executable, "-m", "radon", "cc", "-j", *files], capture_output=True, text=True,
                          encoding="utf-8", check=True)
    data = json.loads(done.stdout)
    assert not [path for path, items in data.items() if isinstance(items, dict)], data   # radon 解析失敗的檔案不能被默默跳過
    worst = max(item["complexity"] for items in data.values() for item in items if isinstance(item, dict))
    assert worst <= 20


def test_flow_map_keeps_columns_links_and_directions():
    from codereview.desktop import flowmap

    flows = [{"symbol": "app.save", "path": "app.py", "line": 3, "tainted": True, "say": "",
              "inputs": [{"kind": "http", "tainted": True}], "outputs": [{"kind": "db", "tainted": True}],
              "tablesRead": ["users"], "tablesWritten": ["users"]},
             {"symbol": "util.helper", "path": "util.py", "line": 1, "tainted": False, "say": "",
              "inputs": [], "outputs": [{"kind": "file", "tainted": False}], "tablesRead": [], "tablesWritten": []}]
    schema = {"tables": [{"name": "users", "columns": ["id"]}, {"name": "unused", "columns": []}]}
    graph = flowmap.build(flows, schema, [("app.py", 0, "util.py", 0)])
    titles = [c["title"] for c in graph["columns"]]
    assert titles[0] == "來源" and titles[-1] == "出口" and "資料表" in titles
    ids = [n["id"] for n in graph["nodes"]]
    assert ids.index("m:app.py") < ids.index("m:util.py")            # 被呼叫的檔案在右邊那一欄
    kinds = {(e["from"], e["to"], e["kind"]): e for e in graph["edges"]}
    assert ("m:app.py", "t:users", "write") in kinds and kinds[("t:users", "m:app.py", "read")]["twoWay"]
    assert kinds[("m:app.py", "m:util.py", "call")]["twoWay"] and ("m:app.py", "o:db", "output") not in kinds
    assert graph["tables"] == 1 and graph["tablesTotal"] == 2


def test_feature_map_links_screens_buttons_and_backend(tmp_path):
    from codereview.desktop import featuremap

    (tmp_path / "Page.qml").write_text(
        'import QtQuick\nItem {\n    Text { text: Backend.title }\n'
        '    Button {\n        text: qsTr("存檔")\n        onClicked: Backend.save()\n    }\n}\n', encoding="utf-8")
    (tmp_path / "backend.py").write_text(
        "from PySide6.QtCore import QObject, Slot, Property\n\nclass Backend(QObject):\n"
        "    @Slot()\n    def save(self):\n        self.write()\n\n    def write(self):\n        pass\n", encoding="utf-8")
    files = [{"path": "Page.qml", "language": "qml"}, {"path": "backend.py", "language": "python"}]
    graph = featuremap.build(tmp_path, files, {}, [], [], [])
    assert graph["hasUi"] and graph["screens"] == ["screen:Page.qml"]
    action = next(n for n in graph["nodes"].values() if n["kind"] == "action")
    targets = {target for target, kind in graph["out"][action["id"]] if kind == "calls"}
    assert "backend.Backend.save" in targets
    assert ("backend.Backend.write", "calls") in graph["out"]["backend.Backend.save"]
