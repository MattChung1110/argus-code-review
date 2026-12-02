"""第 13 代第 5 輪:補測試(可以操作的專案介面換畫面:找不到檔案、語法錯、不是畫面、Item、對話框、存圖)。

和第 21 輪一樣在另一個行程裡真的跑;專案的資料夾不會被動到。
"""
from __future__ import annotations

import shutil
import subprocess
import threading
import time
from pathlib import Path


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_live_ui_switches_between_screens(tmp_path):
    from codereview.desktop import uilive

    root = tmp_path / "app"
    _write(root, "app.qmlproject", 'Project {\n    mainFile: "content/Main.qml"\n}\n')
    _write(root, "content/Main.qml", "import QtQuick\nItem {\n    width: 400; height: 300\n"
                                     "    Rectangle { width: 100; height: 40; color: 'white' }\n}\n")
    _write(root, "content/Card.qml", "import QtQuick\nRectangle {\n    width: 300; height: 200; color: 'gray'\n}\n")
    _write(root, "content/Broken.qml", "import QtQuick\nItem {\n")
    _write(root, "content/Data.qml", "import QtQml\nQtObject {\n    property int n: 1\n}\n")
    _write(root, "content/Ask.qml", "import QtQuick\nimport QtQuick.Controls\nDialog {\n    title: '確認'\n"
                                    "    width: 300; height: 200\n}\n")
    before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
    work, _job = uilive.prepare(root, "", {"content/Main.qml": [4]}, [["bridge", None]])
    proc = subprocess.Popen(uilive.command(work), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf-8", env=uilive.environment())
    lines: list[str] = []
    threading.Thread(target=lambda: [lines.append(x.strip()) for x in proc.stdout], daemon=True).start()

    def wait(*prefixes: str, timeout: float = 30) -> str:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for item in list(lines):
                if item.startswith(prefixes):
                    lines.remove(item)
                    return item
            time.sleep(0.05)
        return ""

    def send(text: str) -> None:
        proc.stdin.write(text + "\n")
        proc.stdin.flush()

    try:
        assert wait("ARGUS-LIVE READY"), lines
        send("select content/Main.qml:4")
        send("open content/Missing.qml")
        assert wait("ARGUS-LIVE OPENFAIL").endswith("讓畫面清單更新。")
        send("open content/Broken.qml")
        assert wait("ARGUS-LIVE OPENFAIL")
        send("open content/Data.qml")
        assert "不是畫面" in wait("ARGUS-LIVE OPENFAIL")
        send("open content/Card.qml")
        assert wait("ARGUS-LIVE OPENED", "ARGUS-LIVE OPENFAIL").startswith("ARGUS-LIVE OPENED")
        send("open content/Ask.qml")
        assert wait("ARGUS-LIVE OPENED", "ARGUS-LIVE OPENFAIL").startswith("ARGUS-LIVE OPENED")
        shot = tmp_path / "now.png"
        send(f"shot {shot}")
        assert wait("ARGUS-LIVE SHOT") and shot.is_file()
    finally:
        try:
            send("quit")
            proc.wait(15)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
            proc.wait(10)
        for pipe in (proc.stdin, proc.stdout):
            if pipe:
                pipe.close()
        shutil.rmtree(work, ignore_errors=True)
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*")) == before
