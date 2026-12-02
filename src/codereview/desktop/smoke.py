"""冒煙測試(Argus.exe --argus-smoke 報告檔):打包好的程式真的能用嗎?

在暫存資料夾裡(不碰使用者的資料與專案)做一遍最基本的事:
  1. 建一個很小的示範專案(裡面有幾個已知的問題);
  2. 用這個執行檔快速檢測它(Ruff、Bandit 會由同一個執行檔當成 Python 呼叫);
  3. 在看不見的視窗裡載入整個介面,打開專案,每一頁都切過去;
  4. 把結果寫成 JSON:有沒有 QML 警告、找到幾個問題、各工具有沒有執行、每一頁有沒有開過。
全部正常時結束碼是 0。打包腳本(packaging/smoke.py)打包完會跑一次。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

SAMPLE = {
    "shop/__init__.py": "",
    "shop/orders.py": (
        "import sqlite3\n\n"
        "PASSWORD = \"hunter2-admin-password\"\n\n\n"
        "def find(conn: sqlite3.Connection, name: str):\n"
        "    return conn.execute(\"SELECT * FROM orders WHERE name = '\" + name + \"'\").fetchall()\n\n\n"
        "def total(prices: list[float]) -> float:\n"
        "    result = 0\n"
        "    for p in prices:\n"
        "        result = result + p\n"
        "    return result\n"
    ),
    "shop/web.py": "from shop.orders import find\n\n\ndef handle(conn, request):\n    return find(conn, request)\n",
}


def _write_sample(root: Path) -> None:
    for relative, body in SAMPLE.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


def run(report_path: str) -> int:
    """跑一遍冒煙測試,把報告寫到 report_path。回傳結束碼(0 = 全部正常)。"""
    started = time.monotonic()
    home = Path(tempfile.mkdtemp(prefix="argus-smoke-"))
    project = home / "demo"
    _write_sample(project)
    os.environ.update(CODEREVIEW_HOME=str(home / "data"), CODEREVIEW_OFFLINE="1", CODEREVIEW_NO_TOUR="1")
    if sys.platform == "win32" or (sys.platform.startswith("linux") and not os.environ.get("DISPLAY")
                                   and not os.environ.get("WAYLAND_DISPLAY")):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # Linux 有螢幕時用它:offscreen 沒有 OpenGL,畫不了 3D
    report: dict = {"ok": False, "steps": []}
    try:
        report.update(_exercise(project))
    except Exception as exc:  # noqa: BLE001 - 冒煙測試要把任何錯誤寫進報告,不能只是當掉
        report["error"] = f"{type(exc).__name__}: {exc}"
    report["seconds"] = round(time.monotonic() - started, 1)
    try:
        Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    finally:                                    # 報告寫不出去也要刪掉暫存資料夾
        shutil.rmtree(home, ignore_errors=True)
    return 0 if report["ok"] else 1


def _screenshot(window, page: str) -> None:
    """有設定 ARGUS_SMOKE_SHOTS(資料夾)時,把每一頁存成圖:在 CI 上看 macOS、Linux 的字型與圖示畫得對不對。"""
    folder = os.environ.get("ARGUS_SMOKE_SHOTS")
    if not folder:
        return
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        window.grabWindow().save(str(Path(folder) / f"{page}.png"))
    except Exception:  # noqa: BLE001 - 截圖只是給人看的,失敗不影響冒煙測試
        pass


def _packaging_checks() -> dict:
    """只有打包後才會出錯的地方(0.2.0 安裝版的兩個問題):
    - 啟動畫面的水晶動畫找得到圖、另一個行程收到的中文不是亂碼;
    - Windows 上叫出來的命令列工具不會開出 cmd 視窗(沒有命令列視窗的程式要裝上 no_console)。"""
    from codereview import __version__
    from codereview.desktop import no_console
    from codereview.desktop import splash as splash_screen

    checks = {"splashAssets": splash_screen.assets_ok()}
    echo = Path(tempfile.mkdtemp(prefix="argus-splash-")) / "echo.txt"
    os.environ["ARGUS_SPLASH_ECHO"] = str(echo)
    sample = "載入檢測引擎 · 繁體中文"
    try:
        remote = splash_screen.start(__version__)
        remote.step(0.5, sample)
        remote.close()
        process = getattr(remote, "_process", None)
        if process is not None:
            process.wait(timeout=30)
        checks["splashText"] = echo.is_file() and f"step|0.500|{sample}" in echo.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001 - 開不起來就算失敗,寫進報告
        checks["splashText"] = False
    finally:
        os.environ.pop("ARGUS_SPLASH_ECHO", None)
        shutil.rmtree(echo.parent, ignore_errors=True)
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        checks["noConsoleWindows"] = no_console.active() and not no_console.has_console()
    return checks


def _exercise(project: Path) -> dict:
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    from codereview.desktop import app as desktop_app
    from codereview.desktop.backend import PAGES, Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan
    from codereview.storage.db import Store, data_dir

    steps: list[str] = []
    store = Store()
    result = run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    tools = result.extra["tools"]
    rules = sorted({f.rule_id for f in result.findings})
    steps.append(f"快速檢測:{len(result.findings)} 個問題")

    app = QApplication.instance() or QApplication([])
    backend = Backend(store, settings=Settings(data_dir() / "settings.json"))
    warnings: list[str] = []
    engine = desktop_app.create_engine(backend, on_warnings=warnings.extend)
    roots = engine.rootObjects()
    if not roots:
        return {"ok": False, "steps": steps, "warnings": warnings[:50], "error": "介面沒有載入"}
    window = roots[0]

    def pump(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)
            request = backend.property("trustRequest") or {}
            if request.get("kind"):                 # 冒煙測試不執行專案的程式
                backend.declineTrust()

    window.show()
    pump(1.5)
    backend.openProject(str(project))
    pump(2)
    shown = []
    for page in PAGES:
        if page == "process":
            continue
        backend.setPage(page)
        pump(0.4)
        if backend.property("page") == page:
            shown.append(page)
            _screenshot(window, page)
    steps.append(f"介面:{len(shown)} 頁都打開過")
    expected = [p for p in PAGES if p != "process"]
    checks = {
        "noQmlWarnings": not warnings,
        "foundFindings": len(result.findings) > 0,
        "secretsFound": any(r.startswith(("SEC", "B105")) for r in rules),
        "ruffRan": tools.get("ruff") == "ran",
        "banditRan": tools.get("bandit") == "ran",
        "selfCheck": bool(result.extra.get("selfCheck", {}).get("ok")),
        "allPages": shown == expected,
        **_packaging_checks(),
    }
    engine.deleteLater()
    app.processEvents()
    store.engine.dispose()
    return {"ok": all(checks.values()), "checks": checks, "steps": steps, "warnings": warnings[:50],
            "findings": len(result.findings), "rules": rules, "tools": tools, "pages": shown}
