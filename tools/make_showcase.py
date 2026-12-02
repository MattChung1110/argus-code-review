"""GitHub 用的展示截圖:用 Argus 自己的程式碼(公開版,反正要開源,資料量也夠大)拍每一種 3D 與 2D 圖。

流程:匯出公開版到 --home 底下 → 用暫時的資料夾做兩次快速檢測(第二次前加一個小改動,歷史才有比較)
→ 英文介面、1.5 倍解析度,一張一張拍 → 3D 網狀圖轉一圈存成 GIF。
不碰使用者的資料與其他專案;畫面上的路徑只有 --home 底下的資料夾。

用法:python tools/make_showcase.py --home C:\\ArgusData\\showcase
輸出:docs/showcase/*.jpg 與 docs/showcase/spin.gif(需要 Pillow;沒有就不做 GIF)
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "showcase"
SIZE = (1440, 900)
SCALE = "1.5"                          # 截圖的實際像素是 2160 × 1350


def prepare(home: Path) -> Path:
    """公開版的 Argus 原始碼放到 home/argus,做第一次快速檢測。回傳專案資料夾。"""
    project = home / "argus"
    data = home / "data"
    if not project.is_dir():
        sys.path.insert(0, str(ROOT / "scripts"))
        import export_public

        project.mkdir(parents=True)
        export_public.export(project)
        # 測試用的樣本專案故意放了一堆問題(給檢測規則抓的):不算進展示的評級與問題數
        shutil.rmtree(project / "tests" / "fixtures", ignore_errors=True)
        shutil.rmtree(project / "src" / "codereview" / "sample", ignore_errors=True)
    if not (data / "codereview.db").is_file():
        data.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "CODEREVIEW_HOME": str(data), "CODEREVIEW_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"}
        scan = [sys.executable, "-m", "codereview.cli", "scan", str(project), "--mode", "quick", "--provider", "none",
                "--lang", "en"]
        subprocess.run(scan, env=env, check=False, capture_output=True)
        # 第二次:加一個小改動(示範用,公開版的副本裡),歷史頁才有「這一版新出現」
        demo = project / "src" / "codereview" / "showcase_change.py"
        demo.write_text('import subprocess\n\n\ndef run(cmd):\n    return subprocess.check_output(cmd, shell=True)\n',
                        encoding="utf-8")
        subprocess.run(scan, env=env, check=False, capture_output=True)
    return project


def child(home: Path, project: Path, hero_only: bool = False) -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    from PySide6.QtWidgets import QApplication

    _app = QApplication([])
    QQuickWindow.setTextRenderType(QQuickWindow.TextRenderType.NativeTextRendering)
    from codereview.desktop import app as desktop_app
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store, data_dir

    backend = Backend(Store(), settings=Settings(data_dir() / "settings.json"), isolate=True)
    engine = desktop_app.create_engine(backend, on_warnings=lambda w: None)
    window = engine.rootObjects()[0]
    window.setWidth(SIZE[0])
    window.setHeight(SIZE[1])
    window.show()
    OUT.mkdir(parents=True, exist_ok=True)
    constants = engine.singletonInstance("CodeReview", "Constants")

    def pump(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)

    def find(name: str, by_class: bool = False):
        for item in window.findChildren(QQuickItem):
            if not item.isVisible():
                continue
            if (by_class and item.metaObject().className().startswith(name)) or (not by_class and item.objectName() == name):
                return item
        return None

    def shot(name: str, wait: float = 3.0) -> None:
        pump(wait)
        window.grabWindow().save(str(OUT / f"{name}.jpg"), "JPG", 86)
        print("shot", name, flush=True)

    def page_item(cls: str):
        pump(1.0)
        return find(cls, by_class=True)

    pump(3)
    backend.setSidebarCollapsed(True)
    backend.openProject(str(project.resolve()))
    pump(6)

    if hero_only:                                   # 中文介面的主視覺:3D 網狀圖依功能分群
        backend.setPage("architecture")
        page_item("ArchitecturePage").setProperty("viewMode", "3d")
        pump(6)
        graph = find("neuroGraph")
        if graph is not None:
            graph.setProperty("legendOpen", False)
            graph.setProperty("mode", "category")
        shot("network-3d-zh", 6)
        return

    # ---- 總覽、問題、修改包、可信度、歷史、檢查項目 ----
    for name, page in (("overview", "overview"), ("findings", "findings"), ("trust", "trust"), ("history", "history"),
                       ("checks", "checks")):
        backend.setPage(page)
        if page == "findings" and backend._rows:
            backend.selectFinding(0)
        shot(name, 4)

    # ---- 架構圖的六種視圖 ----
    backend.setPage("architecture")
    arch = page_item("ArchitecturePage")
    for name, mode in (("architecture-2d", "2d"), ("risk-matrix", "matrix"), ("treemap", "treemap"),
                       ("dependency-matrix", "dsm"), ("call-chain", "calls")):
        arch.setProperty("viewMode", mode)
        if mode == "calls":                       # 呼叫鏈:選一個串起很多函式的(檢測的進入點)
            pump(1.5)
            hits = backend.searchFunctions("run_scan") or backend.searchFunctions("scan")
            if hits:
                backend.selectCallChain(hits[0]["path"], hits[0]["index"])
        shot(name, 4)
    arch.setProperty("viewMode", "3d")
    pump(6)
    graph = find("neuroGraph")
    if graph is not None:
        graph.setProperty("legendOpen", False)       # 展示用:圖例收起來,畫面留給圖
        shot("network-3d", 3)
        graph.setProperty("zoom", 1.45)              # zoom 越大,鏡頭越遠
        shot("network-3d-far", 3)
        graph.setProperty("zoom", 0.62)
        most = graph.property("mostUsed")
        if isinstance(most, int) and most >= 0:
            graph.setProperty("picked", most)
        shot("network-3d-selected", 4)
        constants.setProperty("graphCells", True)
        graph.setProperty("zoom", 0.42)
        shot("network-3d-functions", 4)
        graph.setProperty("picked", -1)
        graph.setProperty("zoom", 1.0)
        for name, mode in (("network-3d-by-category", "category"), ("network-3d-by-severity", "severity")):
            graph.setProperty("mode", mode)
            shot(name, 5)
        graph.setProperty("mode", "structure")
        pump(4)
        spin(graph, pump, window)

    # ---- 資料流與資料庫 ----
    backend.setPage("dataflow")
    flow = page_item("DataflowPage")
    shot("dataflow-2d", 4)
    flow.setProperty("onlyTainted", True)
    shot("dataflow-2d-unvalidated", 3)
    flow.setProperty("onlyTainted", False)
    flow.setProperty("viewMode", "3d")
    shot("dataflow-3d", 6)
    backend.setPage("database")
    db = page_item("DatabasePage")
    shot("database-2d", 4)
    db.setProperty("mode", "3d")
    shot("database-3d", 6)

    # ---- 檢測中(真的開始一次快速檢測,拍到一半) ----
    backend.setPage("launch")
    pump(2)
    backend.startScan("quick")
    for _ in range(400):
        pump(0.1)
        if (backend.property("stagePercent") or 0) >= 0.45:
            break
    shot("scanning", 0.5)
    for _ in range(1800):
        pump(0.2)
        if backend._worker is None:
            break

    # ---- 啟動畫面 ----
    from codereview import __version__
    from codereview.desktop.splash import Splash

    splash = Splash(__version__)
    splash.show()
    splash.step(0.62, "Reading settings and projects", pump=True)
    pump(1.5)
    splash.grab().save(str(OUT / "splash.jpg"), "JPG", 90)
    splash.close()
    print("done", flush=True)


def spin(graph, pump, window) -> None:
    """3D 網狀圖轉一圈:36 格,存成 GIF(縮小到 960 寬)。"""
    try:
        from PIL import Image
    except ImportError:
        print("Pillow 沒有安裝,不做 GIF", flush=True)
        return
    frames = []
    for step in range(36):
        graph.setProperty("spinAngle", step * 10.0)
        pump(0.25)
        image = window.grabWindow()
        path = OUT / "_frame.png"
        image.save(str(path), "PNG")
        with Image.open(path) as frame:
            frames.append(frame.convert("RGB").resize((960, 600), Image.LANCZOS))
    (OUT / "_frame.png").unlink(missing_ok=True)
    palette = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT) for f in frames]
    palette[0].save(OUT / "spin.gif", save_all=True, append_images=palette[1:], duration=80, loop=0, optimize=True)
    print("shot spin.gif", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", required=True, help="a folder for the exported copy and its scan data (not your real data)")
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--hero-only", action="store_true")
    args = parser.parse_args()
    home = Path(args.home)
    if args.child:
        child(home, home / "argus", hero_only=args.hero_only)
        return 0
    if (home / "argus").exists() and not (home / "data" / "codereview.db").exists():
        shutil.rmtree(home / "argus")
    project = prepare(home)
    env = {**os.environ, "CODEREVIEW_HOME": str(home / "data"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "CODEREVIEW_LANG": "en", "QT_SCALE_FACTOR": SCALE, "PYTHONIOENCODING": "utf-8",
           "CODEREVIEW_MEMORY_RESERVE_MB": "300"}               # 拍照時這台電腦常同時在做別的事:檢測不要被記憶體保護擋下
    subprocess.run([sys.executable, __file__, "--child", "--home", str(home)], env=env, check=True)
    subprocess.run([sys.executable, __file__, "--child", "--hero-only", "--home", str(home)],
                   env={**env, "CODEREVIEW_LANG": "zh_TW"}, check=True)
    return 0 if project.is_dir() else 1


if __name__ == "__main__":
    raise SystemExit(main())
