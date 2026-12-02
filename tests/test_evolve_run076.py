"""第 76 輪:問題清單的位置放不下時,原本從中間省略,檔名常被切掉(src/coderev…ecks.py:112)。
現在只省略資料夾那一段,檔名與行號一定看得到;詳細資料的函式名稱放不下時先省略它的結尾。"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"

SCRIPT = textwrap.dedent('''
    import sys
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication, QObject, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtWidgets import QApplication

    ui = Path(sys.argv[1])
    app = QApplication([])
    engine = QQmlEngine()
    engine.addImportPath(str(ui))
    component = QQmlComponent(engine)
    component.setData(b"""
    import QtQuick
    import CodeReview
    Item {
        width: 900; height: 200
        FileLocation { objectName: "wide"; width: 900; text: "src/codereview/analyzers/scale_checks.py:112" }
        FileLocation { objectName: "narrow"; text: "src/codereview/analyzers/scale_checks.py:112" }
        FileLocation { objectName: "symbol"; text: "src/codereview/analyzers/scale_checks.py:112"
                   suffix: "   codereview.analyzers.scale_checks.python_findings" }
        FileLocation { objectName: "bare"; width: 30; text: "setup.py:1" }
        FileLocation { objectName: "windows" }
    }
    """, QUrl.fromLocalFile(str(ui / "CodeReviewContent" / "probe.qml")))
    root = component.create()
    assert root is not None, component.errorString()
    QCoreApplication.processEvents()
    # 寬度照檔名實際要的寬度算(字型在每台電腦上的寬度不同):剛好放得下檔名、多一點點、多不少
    name_width = root.findChild(QObject, "wide").findChild(QObject, "pathName").property("implicitWidth")
    root.findChild(QObject, "narrow").setProperty("width", name_width + 40)
    root.findChild(QObject, "symbol").setProperty("width", name_width + 200)
    windows = root.findChild(QObject, "windows")
    windows.setProperty("text", "C:" + chr(92).join(["", "work", "project", "pkg", "module.py:9"]))
    windows.setProperty("width", name_width)
    for _ in range(5):
        QCoreApplication.processEvents()
    for name in ("wide", "narrow", "symbol", "bare", "windows"):
        box = root.findChild(QObject, name)
        parts = {p: box.findChild(QObject, p) for p in ("pathFolder", "pathName", "pathSuffix")}
        print(name, box.property("name"), box.property("elided"),
              *[f"{p}={bool(o.property('truncated')) and o.property('visible')}/{round(o.property('width'))}"
                for p, o in parts.items()],
              "gap=%d" % round(parts["pathName"].property("x") - (parts["pathFolder"].property("contentWidth")
                                                                  if parts["pathFolder"].property("visible") else 0)))
''')


def _run() -> dict[str, list[str]]:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT / "ui")], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=120, cwd=ROOT, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    return {line.split()[0]: line.split()[1:] for line in done.stdout.splitlines() if line.strip()}


def _part(fields: list[str], name: str) -> tuple[bool, int]:
    value = next(f for f in fields if f.startswith(name + "="))[len(name) + 1:]
    truncated, width = value.split("/")
    return truncated == "True", int(width)


def test_file_name_stays_whole_when_the_path_is_too_long():
    rows = _run()
    assert rows["wide"][:2] == ["scale_checks.py:112", "False"]                    # 放得下:整段照原樣
    assert rows["narrow"][:2] == ["scale_checks.py:112", "True"]
    assert _part(rows["narrow"], "pathFolder")[0] and not _part(rows["narrow"], "pathName")[0]   # 只省略資料夾
    folder_cut, _ = _part(rows["symbol"], "pathFolder")
    suffix_cut, suffix_width = _part(rows["symbol"], "pathSuffix")
    assert not _part(rows["symbol"], "pathName")[0] and suffix_cut and suffix_width > 0   # 函式名稱先省略結尾,但還看得到一段
    assert rows["bare"][0] == "setup.py:1"                                           # 沒有資料夾:窄到放不下時才省略檔名
    assert all(fields[-1] == "gap=0" for fields in rows.values())                     # 省略過的資料夾和檔名之間不留空白
    assert rows["windows"][0] == "module.py:9" and not _part(rows["windows"], "pathName")[0]   # Windows 的反斜線也認得


def test_finding_list_detail_and_popup_use_it():
    for name in ("FindingRow.qml", "FindingDetail.qml", "IssuePopup.qml"):
        text = (UI / name).read_text(encoding="utf-8")
        assert "FileLocation {" in text, name
    detail = (UI / "FindingDetail.qml").read_text(encoding="utf-8")
    assert 'detail.f.location + (detail.f.symbol' not in detail                        # 不再把函式名稱接在同一段裡從中間省略
