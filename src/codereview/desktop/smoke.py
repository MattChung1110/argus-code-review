"""冒煙測試(Argus.exe --argus-smoke 報告檔):打包好的程式真的能用嗎?

在暫存資料夾裡(不碰使用者的資料與專案)做一遍最基本的事:
  1. 建一個很小的示範專案(裡面有幾個已知的問題);
  2. 用這個執行檔快速檢測它(Ruff、Bandit 會由同一個執行檔當成 Python 呼叫);
  3. 在看不見的視窗裡載入整個介面,打開專案,每一頁都切過去;
  4. 走一遍修改的循環:匯出繁中與英文的修改包、填好回報再匯入確認、匯出 HTML 報告與 CSV(fix_loop_checks);
  5. 第 38 代:換成德文、日文、简体中文、英文;匯出 Excel、PDF、JSON、SARIF;知識庫;網路不通時檢查更新;
     實測檢測一個函式;改一點再檢測、比較兩次(walkthrough_checks);四種 3D 視圖真的畫出東西(view3d_checks,
     Windows 的 offscreen 只有軟體繪圖,所以在另一個行程用看不見的一般視窗畫);
  6. 把結果寫成 JSON:有沒有 QML 警告、找到幾個問題、各工具有沒有執行、每一頁有沒有開過、每一項檢查的結果。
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


# 回報範本的欄位(兩種語言):冒煙測試替「代理」填一份回報,第一個任務「已修正」、第二個「誤報」
REPORT_FIELDS = {
    "zh_TW": {"start": "- 開工確認:", "agent": "- 代理:", "conclusion": "- 結論:", "cause": "- 根本原因:",
              "change": "- 怎麼改:", "files": "- 修改的檔案:", "tests": "- 測試:", "reason": "- 理由:",
              "fixed": "已修正", "false_positive": "誤報"},
    "en": {"start": "- Start confirmed:", "agent": "- Agent:", "conclusion": "- Conclusion:", "cause": "- Root cause:",
           "change": "- Fix approach:", "files": "- Files changed:", "tests": "- Tests:", "reason": "- Reason:",
           "fixed": "Fixed", "false_positive": "False positive"},
}


def fill_report(template: str, lang: str) -> str:
    """把回報範本填成代理交回來的樣子:開工確認與代理;第 1 個任務「已修正」(附原因),第 2 個「誤報」(附理由)。"""
    f = REPORT_FIELDS[lang]
    answers = [
        {"conclusion": f["fixed"], "cause": "string concatenation built the SQL", "change": "parameterized query",
         "files": "shop/orders.py:7", "tests": "python -m pytest -> 3 passed",
         "reason": "the query now uses a placeholder"},
        {"conclusion": f["false_positive"], "reason": "smoke test sample: the value is a fixed demo string, not user input"},
    ]
    task = -1
    out = []
    for line in template.splitlines():
        if line.startswith("## T"):
            task += 1
        elif task < 0 and line.startswith(f["start"]):
            line = f"{f['start']} 2026-12-02 10:00"
        elif task < 0 and line.startswith(f["agent"]):
            line = f"{f['agent']} Argus smoke test"
        elif 0 <= task < len(answers):
            for key, value in answers[task].items():
                if line.startswith(f[key]):
                    line = f"{f[key]} {value}"
        out.append(line)
    return "\n".join(out) + "\n"


def _guard(checks: dict, errors: list[str], name: str, step) -> None:
    """跑一個檢查;出錯時那一項算失敗,錯誤寫進報告(其他檢查照常跑)。"""
    try:
        checks[name] = bool(step())
    except Exception as exc:  # noqa: BLE001 - 冒煙測試要把錯誤寫進報告
        checks[name] = False
        errors.append(f"{name}: {type(exc).__name__}: {exc}")


def fix_loop_checks(backend, out: Path) -> tuple[dict, list[str]]:
    """修改的循環在打包版也能走完(第 36 代 R9-1):用 Backend 和畫面上同一條路
    匯出繁體中文與英文的修改包、填好回報再匯入確認、匯出 HTML 報告與 CSV。
    backend 要已經開好一個有檢測結果的專案;out 是被檢測的專案以外的資料夾。回傳 (checks, 說明)。"""
    from codereview.reports import fixreport

    out.mkdir(parents=True, exist_ok=True)
    checks: dict = {}
    notes: list[str] = []
    original = backend._settings.values.get("language", "auto")
    packs: dict[str, tuple[str, Path]] = {}

    def export_packs() -> bool:
        heads = {"zh_TW": "# 修改計畫", "en": "# Fix plan"}
        for lang, name in (("zh_TW", "修改包_第1輪.md"), ("en", "fix-plan_round2.md")):
            backend.setLanguage(lang)
            rows, _later = backend._first_batch(backend._exportable(backend._plan_rows()))
            if len(rows) < 2:
                notes.append(f"fixPackExport: only {len(rows)} task(s) to export")
                return False
            target = out / f"{backend.projectName}_{name}"
            template = Path(backend.write_fix_plan(str(target), rows))
            worksheet = target.read_text(encoding="utf-8")
            if not (worksheet.startswith(heads[lang]) and template.is_file()):
                notes.append(f"fixPackExport: {lang} worksheet or template is wrong")
                return False
            packs[lang] = (backend._last_batch, template)
        return True

    def import_reports() -> bool:
        for lang in ("en", "zh_TW"):
            backend.setLanguage(lang)
            batch, template = packs[lang]
            parsed = fixreport.parse_report(template.read_text(encoding="utf-8"))
            wanted = [item["fingerprint"] for item in parsed["items"][:2]]
            filled = out / backend.report_name(batch, lang)
            filled.write_text(fill_report(template.read_text(encoding="utf-8"), lang), encoding="utf-8", newline="\n")
            report = backend.load_fix_report(str(filled))
            items = {r["fingerprint"]: r for r in report.get("items", [])}
            claims = [items.get(fp, {}).get("claimed") for fp in wanted]
            verdicts = [items.get(fp, {}).get("verdict") for fp in wanted]
            backend.closeFixReport()
            if claims != ["fixed", "false_positive"] or not all(verdicts):
                notes.append(f"reportImport: {lang} claims {claims}, verdicts {verdicts}")
                return False
        return True

    def html_report() -> bool:
        for lang in ("en", "zh_TW"):
            backend.setLanguage(lang)
            path = backend.write_html_report()
            text = Path(path).read_text(encoding="utf-8") if path else ""
            if "</html>" not in text or backend.projectName not in text:
                notes.append(f"htmlReport: {lang} report is empty or incomplete")
                return False
        return True

    def csv_export() -> bool:
        backend.setLanguage("en")
        target = out / f"{backend.projectName}_scan.csv"
        if not backend.write_csv(str(target)):
            return False
        lines = [line for line in target.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        return len(lines) >= 1 + len(backend._rows) > 1

    try:
        _guard(checks, notes, "fixPackExport", export_packs)
        _guard(checks, notes, "reportImport", lambda: bool(packs) and import_reports())
        _guard(checks, notes, "htmlReport", html_report)
        _guard(checks, notes, "csvExport", csv_export)
    finally:
        backend.setLanguage(original)
    return checks, notes


# ---- 第 38 代 R9-1:使用者實際走過一遍時,打包版還沒涵蓋的地方 ----
# 3D 視圖(QtQuick3D 外掛與材質)、其他介面語言(.qm、OpenCC、backend_<代碼>.json)、XLSX/PDF/JSON/SARIF、
# 歷史比較、知識庫(methods.json 與英文內文)、實測檢測(打包版當 python 呼叫自己執行函式)、離線的更新檢查。

def _wait_for(condition, timeout: float, pump=None) -> bool:
    """處理事件直到 condition() 成立或超過 timeout 秒。pump:冒煙測試的 pump(會順便拒絕信任詢問)。"""
    from PySide6.QtCore import QCoreApplication

    end = time.monotonic() + timeout
    while True:
        if condition():
            return True
        if time.monotonic() >= end:
            return False
        if pump is not None:
            pump(0.02)
        else:
            QCoreApplication.processEvents()
            time.sleep(0.005)


def _pause(pump, seconds: float) -> None:
    """讓畫面跑一下(換語言、匯出之後)。不必等頁面建好:離開的頁建到一半不會被拿掉(R10-2 修好了)。"""
    if pump is not None:
        pump(seconds)
    else:
        _wait_for(lambda: False, seconds)


# (檢查名稱, 頁面, 頁面元件的類別名稱開頭, 換成 3D 要設的屬性);None:那一頁的 3D 圖不用切換,捲到才建立
VIEWS_3D = (
    ("view3dMesh", "overview", "OverviewPage", None),
    ("view3dArchitecture", "architecture", "ArchitecturePage", "viewMode"),
    ("view3dDataflow", "dataflow", "DataflowPage", "viewMode"),
    ("view3dDatabase", "database", "DatabasePage", "mode"),
)
# QtQuick3D 自己的警告(材質、網格、著色器讀不到)不經過 QML 引擎:另外裝訊息處理器收
_3D_MESSAGE_MARKS = ("qt.quick3d", "qt.rhi", "qssg", "quick3d", "shader", "failed to load", "could not load")


def _visible_items(window, prefix: str, root=None) -> list:
    from PySide6.QtQuick import QQuickItem

    scope = root if root is not None else window
    return [item for item in scope.findChildren(QQuickItem)
            if item.metaObject().className().startswith(prefix) and item.isVisible()]


def renders_3d(window) -> bool:
    """這個視窗的畫面是用 RHI(Direct3D、Metal、Vulkan、OpenGL)畫的嗎?offscreen 平台只有軟體繪圖,畫不了 3D。"""
    from PySide6.QtQuick import QSGRendererInterface

    face = window.rendererInterface() if hasattr(window, "rendererInterface") else None
    if face is None:
        return False
    return QSGRendererInterface.isApiRhiBased(face.graphicsApi())


def _scroll_into_view(item) -> None:
    """item 在可以捲動的頁面裡(總覽的網狀圖在下面):捲到看得見它。"""
    from PySide6.QtCore import QPointF

    holder = item.parentItem()
    while holder is not None and not holder.inherits("QQuickFlickable"):
        holder = holder.parentItem()
    if holder is None:
        return
    content = holder.property("contentItem")
    top = item.mapToItem(content, QPointF(0, 0)).y() if content is not None else 0.0
    most = max(float(holder.property("contentHeight") or 0) - holder.height(), 0.0)
    holder.setProperty("contentY", min(max(top - 20, 0.0), most))


def _drawn_points(window, item) -> int:
    """View3D 畫了東西嗎:比較它顯示與藏起來時的截圖(它的範圍縮成 160×100),數有幾個點不一樣。
    沒有 RHI、或 Quick 3D 的外掛或材質讀不到時,View3D 什麼都畫不出來,兩張圖一樣。"""
    from PySide6.QtCore import QPointF, QRect, Qt

    def grab():
        image = window.grabWindow()
        ratio = image.width() / max(window.width(), 1)
        corner = item.mapToScene(QPointF(0, 0))
        area = QRect(int(corner.x() * ratio), int(corner.y() * ratio), int(item.width() * ratio),
                     int(item.height() * ratio)).intersected(image.rect())
        if area.isEmpty():
            return None
        return image.copy(area).scaled(160, 100, Qt.AspectRatioMode.IgnoreAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)

    shown = grab()
    item.setVisible(False)
    hidden = grab()
    item.setVisible(True)
    if shown is None or hidden is None:
        return 0
    return sum(shown.pixel(x, y) != hidden.pixel(x, y) for x in range(160) for y in range(100))


def view3d_checks(window, backend, pump, warnings: list[str]) -> tuple[dict, list[str]]:
    """每一種 3D 視圖(網狀圖、架構、資料流、資料庫)真的建出 View3D 並畫出東西,而且沒有 QML 或 Quick 3D 的警告。
    打包版少了 QtQuick3D 外掛、材質或著色器時,這裡會失敗。window 要用 RHI 畫(renders_3d)。回傳 (checks, 說明)。"""
    from PySide6.QtCore import QPointF, QtMsgType, qInstallMessageHandler
    from PySide6.QtQuick import QQuickItem

    checks: dict = {}
    notes: list[str] = []
    messages: list[str] = []

    def on_message(kind, context, text) -> None:
        if kind in (QtMsgType.QtDebugMsg, QtMsgType.QtInfoMsg):
            return
        where = f"{getattr(context, 'category', '') or ''} {text}".lower()
        if any(mark in where for mark in _3D_MESSAGE_MARKS):
            messages.append(f"{getattr(context, 'category', '')}: {text}")

    def one(name: str, page: str, cls: str, prop: str | None) -> bool:
        before_warnings, before_messages = len(warnings), len(messages)
        backend.setPage(page)
        if not _wait_for(lambda: bool(_visible_items(window, cls)), 5, pump):
            notes.append(f"{name}: {page} page did not appear")
            return False
        holder = _visible_items(window, cls)[0]
        if prop is not None:
            holder.setProperty(prop, "3d")
        else:                                   # 總覽的網狀圖:捲到看得見才建立,這裡直接叫它建立
            slot = next((i for i in holder.findChildren(QQuickItem) if i.objectName() == "overviewNeuro"), None)
            if slot is None or slot.parentItem() is None:
                notes.append(f"{name}: no overviewNeuro loader")
                return False
            _scroll_into_view(slot)
            slot.parentItem().setProperty("seen", True)
        if not _wait_for(lambda: bool(_visible_items(window, "QQuick3DViewport", holder)), 10, pump):
            notes.append(f"{name}: no View3D was created")
            return False
        pump(0.8)                               # 讓場景載入網格與材質(讀不到時 Quick 3D 會發出警告)
        view = _visible_items(window, "QQuick3DViewport", holder)[0]
        if prop is None:
            _scroll_into_view(view)
            pump(0.2)
        drawn = _drawn_points(window, view)
        if prop is not None:
            holder.setProperty(prop, "2d")
        new = warnings[before_warnings:] + messages[before_messages:]
        if new:
            notes.append(f"{name}: " + " | ".join(new[:3]))
        if drawn < 20:
            corner = view.mapToScene(QPointF(0, 0))
            notes.append(f"{name}: View3D was created but drew nothing ({drawn} of 16000 points changed; "
                         f"at {corner.x():.0f},{corner.y():.0f} size {view.width():.0f}x{view.height():.0f}, "
                         f"window {window.width()}x{window.height()})")
        return drawn >= 20 and not new

    previous = qInstallMessageHandler(on_message)
    try:
        for name, page, cls, prop in VIEWS_3D:
            _guard(checks, notes, name, lambda: one(name, page, cls, prop))   # noqa: B023 - 當場就呼叫
    finally:
        qInstallMessageHandler(previous)
    return checks, notes


# 換語言:QML 的一個字(ProjectHeader 的「總覽」)與後端的一句話(清理的通知)都要跟著換
LANGUAGE_SAMPLES = {
    "de": ("Übersicht", "Nothing to clean up under the current rules."),
    "ja": ("概要", "Nothing to clean up under the current rules."),
    "zh_CN": ("总览", "照现在的规则,没有要清理的东西。"),
    "en": ("Overview", "Nothing to clean up under the current rules."),
}
LANGUAGE_SENTENCE = "照現在的規則,沒有要清理的東西。"


def language_checks(backend, pump=None) -> tuple[dict, list[str]]:
    """切換到德文、日文、简体中文與英文:翻譯檔(.qm)載得進來、介面的字翻過去、後端的句子跟著換;最後換回原本的語言。
    backend 要已經裝好翻譯器(app.create_engine 會裝)。"""
    from PySide6.QtCore import QCoreApplication

    from codereview.desktop.i18n import english_label

    checks: dict = {}
    notes: list[str] = []
    original = backend._settings.values.get("language", "auto")
    translations = getattr(backend, "_i18n", None)

    def one(code: str) -> bool:
        word, sentence = LANGUAGE_SAMPLES[code]
        backend.setLanguage(code)
        _pause(pump, 0.3)
        loaded = translations is not None and translations.code == code
        ui = QCoreApplication.translate("ProjectHeader", "總覽")
        said = backend._in_language(LANGUAGE_SENTENCE)
        label = english_label("誤報") if code == "en" else "False positive"     # 英文的固定標籤讀 backend_en.json
        ok = loaded and ui == word and said == sentence and label == "False positive"
        if not ok:
            notes.append(f"language {code}: qm={'yes' if loaded else 'no'} ui={ui!r} backend={said!r} label={label!r}")
        return ok

    try:
        _guard(checks, notes, "languageDe", lambda: one("de"))
        _guard(checks, notes, "languageJa", lambda: one("ja"))
        _guard(checks, notes, "languageZhCN", lambda: one("zh_CN"))
        _guard(checks, notes, "languageEn", lambda: one("en"))
    finally:
        backend.setLanguage(original)
        _pause(pump, 0.3)
    return checks, notes


def export_checks(backend, out: Path, pump=None) -> tuple[dict, list[str]]:
    """匯出 Excel、PDF、JSON 與 SARIF:檔案存在、不是空的、讀得回來(xlsx 是 zip、PDF 開頭 %PDF、JSON 解得開、
    SARIF 是 2.1.0 版而且有結果)。"""
    import zipfile

    from codereview.reports import exports

    out.mkdir(parents=True, exist_ok=True)
    checks: dict = {}
    notes: list[str] = []
    count = len(backend._rows)
    original = backend._settings.values.get("language", "auto")

    def written(kind: str) -> Path:
        target = out / f"{backend.projectName}_scan.{kind}"
        if kind == "sarif":
            exports.write_sarif(backend._store, backend._scan["id"], target, backend._lang())
        elif not backend.write_export(kind, str(target)):
            raise OSError(f"write_export({kind}) returned False")
        if not target.is_file() or target.stat().st_size == 0:
            raise OSError(f"{target.name} is missing or empty")
        return target

    def xlsx() -> bool:
        with zipfile.ZipFile(written("xlsx")) as book:
            return "xl/workbook.xml" in book.namelist() and book.testzip() is None

    def pdf() -> bool:
        return written("pdf").read_bytes()[:5] == b"%PDF-"

    def as_json() -> bool:
        data = json.loads(written("json").read_text(encoding="utf-8"))
        return isinstance(data, dict) and len(data.get("findings") or []) >= 1

    def sarif() -> bool:
        data = json.loads(written("sarif").read_text(encoding="utf-8"))
        results = (data.get("runs") or [{}])[0].get("results") or []
        return data.get("version") == "2.1.0" and len(results) >= 1

    try:
        backend.setLanguage("en")
        _pause(pump, 0.3)
        _guard(checks, notes, "xlsxExport", xlsx)
        _guard(checks, notes, "pdfExport", pdf)
        _guard(checks, notes, "jsonExport", as_json)
        _guard(checks, notes, "sarifExport", sarif)
    finally:
        backend.setLanguage(original)
        _pause(pump, 0.3)
    if count == 0:
        notes.append("exports: the scan has no findings")
    return checks, notes


# 第二次檢測前的改動:修好寫死的密碼(樣本故意放的假密碼,拆成兩段字串免得被自我檢測當成真的)、多一個 eval(歷史比較才有「新出現」與「修好」);
# 補上資料表的定義(資料庫的 3D 視圖要有資料表才畫得出來,3D 的檢查在歷史比較之後)
SAMPLE_CHANGED = {
    "shop/schema.sql": "CREATE TABLE orders (\n    id INTEGER PRIMARY KEY,\n    name TEXT NOT NULL,\n    price REAL\n);\n",
    "shop/orders.py": SAMPLE["shop/orders.py"].replace("PASSWORD = " + '"hunter2-admin-password"', "PASSWORD = None"),
    "shop/web.py": SAMPLE["shop/web.py"] + "\n\ndef calc(expression: str):\n    return eval(expression)\n",
}


def history_checks(backend, store, project: Path, pump=None) -> tuple[dict, list[str]]:
    """改一點再檢測一次,歷史頁比較這兩次:新出現與修好的數字要和總覽、歷史清單一樣。"""
    from codereview.scan import ScanOptions, run_scan

    checks: dict = {}
    notes: list[str] = []

    def compare() -> bool:
        for relative, body in SAMPLE_CHANGED.items():
            (project / relative).write_text(body, encoding="utf-8")
        run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
        backend.openProject(str(project))
        history = backend._history_view()
        if len(history) < 2:
            notes.append(f"historyCompare: {len(history)} scan(s) in history")
            return False
        older, newer = history[-2]["id"], history[-1]["id"]
        backend.compareScans(newer, older)              # 先選哪一個都一樣:從舊的比到新的
        _wait_for(lambda: not backend._scan_comparison().get("loading", True), 15, pump)
        result = backend._scan_comparison()
        overview_new = len(backend._appeared()[1])
        overview_fixed = backend._diff_summary()["fixed"]
        got = (result.get("fromId"), result.get("toId"), result.get("newCount"), result.get("fixedCount"))
        want = (older, newer, overview_new, overview_fixed)
        listed = (history[-1]["newCount"], history[-1]["fixedCount"])
        ok = result.get("active") and not result.get("loading") and got == want and listed == want[2:] \
            and overview_new > 0 and overview_fixed > 0
        backend.clearComparison()
        if not ok:
            notes.append(f"historyCompare: comparison {got}, overview {want}, history row {listed}")
        return bool(ok)

    _guard(checks, notes, "historyCompare", compare)
    return checks, notes


def knowledge_checks(backend, pump=None) -> tuple[dict, list[str]]:
    """知識庫頁:內建的檢測方法讀得出來(methods.json),英文介面有英文的內文。"""
    checks: dict = {}
    notes: list[str] = []
    original = backend._settings.values.get("language", "auto")

    def entries() -> bool:
        backend.setLanguage("en")
        _pause(pump, 0.3)
        data = backend._knowledge()
        items = data.get("entries") or []
        english = [e for e in items if isinstance(e.get("what"), str) and e["what"].isascii() and len(e["what"]) > 20]
        if len(items) < 20 or len(english) < len(items) // 2 or data.get("problem"):
            notes.append(f"knowledgeBase: {len(items)} entries, {len(english)} with English text, "
                          f"problem {data.get('problem')!r}")
            return False
        return True

    try:
        _guard(checks, notes, "knowledgeBase", entries)
    finally:
        backend.setLanguage(original)
        _pause(pump, 0.3)
    return checks, notes


RUNTIME_SAMPLE = {
    "calc/__init__.py": "",
    "calc/sums.py": ("def total(prices: list[float]) -> float:\n    result = 0\n    for p in prices:\n"
                     "        result = result + p\n    return result\n"),
}


def runtime_checks(store, folder: Path) -> tuple[dict, list[str]]:
    """實測檢測一個只有一個函式的小專案:在副本上真的執行那個函式(打包版是把自己當成 python 呼叫)。"""
    from codereview import memory
    from codereview.scan import ScanOptions, run_scan
    from codereview.trust import behaviour

    checks: dict = {}
    notes: list[str] = []

    def runtime() -> bool:
        for relative, body in RUNTIME_SAMPLE.items():
            path = folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        # 這台電腦當下的可用記憶體不足保留值時,實測會先不執行(記成「還沒執行」);冒煙測試要的是執行得起來,
        # 所以保留值調成 0(系統只剩不到 512 MB 的底線照舊)
        reserve = os.environ.get("CODEREVIEW_MEMORY_RESERVE_MB")
        os.environ["CODEREVIEW_MEMORY_RESERVE_MB"] = "0"
        memory._last["at"] = -1e9                     # 不用半秒內記住的答案
        try:
            result = run_scan(folder, store, "dynamic",
                              options=ScanOptions(behaviour=True, stress=False, run_tests=False))
        finally:
            if reserve is None:
                os.environ.pop("CODEREVIEW_MEMORY_RESERVE_MB", None)
            else:
                os.environ["CODEREVIEW_MEMORY_RESERVE_MB"] = reserve
        state = result.extra.get("behaviour") or {}
        ran = result.extra.get("tools", {}).get("behaviour")
        # 每一組資料的結果:pass(正常回傳)/ error(函式丟出例外)才算真的執行到;
        # crash、load_error 多半是打包版少了東西(例如執行函式用的 harness.py 不在磁碟上)
        statuses = sorted({entry.get("st", "") for entry in (state.get("baseline") or {}).values()})
        if ran != "ran" or state.get("functions", 0) < 1 or state.get("ran", 0) < 1 or state.get("unstable")                 or "pass" not in statuses or set(statuses) & set(behaviour.INCOMPARABLE):
            notes.append(f"runtimeScan: behaviour {ran}, results {statuses}, " + ", ".join(
                f"{k} {state.get(k)}" for k in ("functions", "cases", "ran", "pending", "unstable", "seconds")))
            return False
        return True

    _guard(checks, notes, "runtimeScan", runtime)
    return checks, notes


def update_checks(backend, pump=None) -> tuple[dict, list[str]]:
    """檢查更新:網路不通時回傳「讀不到」的結果、不丟例外;離線模式直接說不檢查;畫面上的按鈕也一樣。"""
    import socket

    from codereview import release_notes
    from codereview.desktop import maintenance

    checks: dict = {}
    notes: list[str] = []
    tried: list[str] = []

    def blocked(*args, **_kwargs):
        tried.append(str(args[0] if args else ""))
        raise OSError("network blocked by the smoke test")

    def update() -> bool:
        build = release_notes.CURRENT["build"]
        offline = os.environ.pop("CODEREVIEW_OFFLINE", None)
        saved = socket.getaddrinfo, socket.socket.connect
        socket.getaddrinfo, socket.socket.connect = blocked, blocked      # 不連網:查名稱與連線都直接失敗
        try:
            no_network = maintenance.check_update("", build, timeout=3)  # 走真的連網那條路(https、GitHub 的網址)
        finally:
            socket.getaddrinfo, socket.socket.connect = saved
            os.environ["CODEREVIEW_OFFLINE"] = "1"
        try:
            quiet = maintenance.check_update("", build)                   # 離線模式:直接說不檢查
            backend.checkUpdate("")                                       # 設定頁的「立即檢查更新」
            _wait_for(lambda: (getattr(backend, "_update_info", None) or {}).get("state") != "checking", 10, pump)
            shown = getattr(backend, "_update_info", None) or {}
        finally:
            if offline is None:
                os.environ.pop("CODEREVIEW_OFFLINE", None)
            else:
                os.environ["CODEREVIEW_OFFLINE"] = offline
        ok = no_network.get("state") == "error" and bool(tried) and quiet.get("state") == "error" \
            and "離線" in quiet.get("text", "") and shown.get("state") == "error"
        if not ok:
            notes.append(f"updateOffline: blocked {no_network} (tried {len(tried)}), offline {quiet}, button {shown}")
        return ok

    _guard(checks, notes, "updateOffline", update)
    return checks, notes


def _pumper(backend):
    """處理事件一段時間;冒煙測試不執行專案的程式,跳出信任詢問就拒絕。"""
    from PySide6.QtCore import QCoreApplication

    def pump(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)
            request = backend.property("trustRequest") or {}
            if request.get("kind"):
                backend.declineTrust()

    return pump


def child_3d(project: str, report_path: str) -> int:
    """另一個行程(Windows):offscreen 平台只有軟體繪圖、畫不了 3D,所以 3D 視圖在這裡用一般的視窗畫。
    視窗完全透明、不出現在工作列、不接收滑鼠與鍵盤(放在螢幕外的視窗 Windows 不會畫,所以留在螢幕上但看不見)。
    用同一個資料夾(CODEREVIEW_HOME)裡已經檢測好的專案。結果寫成 JSON。"""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from codereview.desktop import app as desktop_app
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store, data_dir

    report: dict = {"checks": {}, "notes": []}
    try:
        app = QApplication.instance() or QApplication([])
        store = Store()
        backend = Backend(store, settings=Settings(data_dir() / "settings.json"))
        warnings: list[str] = []
        engine = desktop_app.create_engine(backend, on_warnings=warnings.extend, visible=False)
        window = engine.rootObjects()[0]
        window.setFlags(window.flags() | Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                        | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        window.setOpacity(0.0)
        pump = _pumper(backend)
        window.show()
        pump(1.0)
        backend.openProject(project)
        pump(1.0)
        report["rhi"] = renders_3d(window)
        if report["rhi"]:
            report["checks"], report["notes"] = view3d_checks(window, backend, pump, warnings)
        else:
            report["checks"] = {name: False for name, *_ in VIEWS_3D}
            report["notes"] = ["3D: this window is not drawn with RHI (Direct3D / Metal / Vulkan / OpenGL)"]
        report["warnings"] = warnings[:20]
        engine.deleteLater()
        app.processEvents()
        store.engine.dispose()
    except Exception as exc:  # noqa: BLE001 - 寫進報告,由主行程判斷
        report["notes"].append(f"3D child: {type(exc).__name__}: {exc}")
    Path(report_path).write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    return 0


def view3d_in_child(project: Path, timeout: int = 120) -> tuple[dict, list[str]]:
    """在另一個行程(一般的視窗)跑 3D 視圖的檢查。打包版用同一個執行檔當 python 執行(-c)。"""
    import subprocess

    report_path = project.parent / "smoke-3d.json"
    code = ("import sys; from codereview.desktop import smoke; "
            "raise SystemExit(smoke.child_3d(sys.argv[1], sys.argv[2]))")
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)
    if not getattr(sys, "frozen", False):            # 從原始碼跑:子行程也要找得到 codereview
        source = str(Path(__file__).resolve().parents[2])
        env["PYTHONPATH"] = os.pathsep.join(p for p in (source, env.get("PYTHONPATH", "")) if p)
    names = [name for name, *_ in VIEWS_3D]
    try:
        done = subprocess.run([sys.executable, "-c", code, str(project), str(report_path)], env=env, timeout=timeout,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        return dict.fromkeys(names, False), [f"3D child: {type(exc).__name__}: {exc}"]
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        said = f"3D child wrote no report ({type(exc).__name__}, exit code {done.returncode}): {done.stderr[-800:]}"
        return dict.fromkeys(names, False), [said]
    checks = {name: bool(report.get("checks", {}).get(name)) for name in names}
    # 每一種視圖自己的警告已經算進那一項;這裡另外列出子行程的 QML 警告,方便看
    notes = list(report.get("notes") or []) + [f"3D child QML warning: {w}" for w in report.get("warnings") or []]
    if done.returncode != 0:
        notes.append(f"3D child exit code {done.returncode}: {done.stderr[-800:]}")
    return checks, notes


def walkthrough_checks(backend, store, project: Path, out: Path, pump=None,
                       warnings: list[str] | None = None) -> tuple[dict, list[str], list[str]]:
    """不用畫面也能跑的那幾項(語言、匯出、歷史比較、知識庫、實測、更新檢查)。回傳 (checks, 說明, 每一項花的秒數)。
    歷史比較會改專案再檢測一次,放在最後。warnings:QML 警告的清單(有給時,每一項後面註明那一段多了幾個)。"""
    checks: dict = {}
    notes: list[str] = []
    timings: list[str] = []
    for label, step in (("languages", lambda: language_checks(backend, pump)),
                        ("exports", lambda: export_checks(backend, out, pump)),
                        ("knowledge", lambda: knowledge_checks(backend, pump)),
                        ("update", lambda: update_checks(backend, pump)),
                        ("runtime", lambda: runtime_checks(store, out.parent / "runtime_demo")),
                        ("history", lambda: history_checks(backend, store, project, pump))):
        started, before = time.monotonic(), len(warnings or [])
        found, said = step()
        checks.update(found)
        notes += said
        extra = len(warnings or []) - before
        timings.append(f"{label} {round(time.monotonic() - started, 1)}s" + (f" (+{extra} QML warnings)" if extra else ""))
    return checks, notes, timings


def _exercise(project: Path) -> dict:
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
    pump = _pumper(backend)                         # 冒煙測試不執行專案的程式:信任詢問一律拒絕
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
    loop_started = time.monotonic()
    loop_checks, loop_notes = fix_loop_checks(backend, project.parent / "exports")
    pump(0.5)
    steps.append(f"修改包、匯入回報、HTML 報告與 CSV:{round(time.monotonic() - loop_started, 1)} 秒")
    steps += loop_notes
    more_started = time.monotonic()
    walk_checks, walk_notes, walk_times = walkthrough_checks(backend, store, project, project.parent / "exports", pump,
                                                             warnings)
    pump(0.3)
    steps.append(f"語言、匯出、知識庫、更新檢查、實測、歷史比較:{', '.join(walk_times)}")
    solid_started = time.monotonic()
    if renders_3d(window):                          # 有 RHI(macOS、有螢幕的 Linux):就在這個視窗畫 3D
        solid_checks, solid_notes = view3d_checks(window, backend, pump, warnings)
        where = "這個視窗"
    elif sys.platform == "win32":                   # offscreen 只有軟體繪圖:另一個行程用螢幕外的一般視窗畫
        solid_checks, solid_notes = view3d_in_child(project)
        where = "另一個行程"
    else:                                           # 沒有螢幕的 Linux:畫不了 3D,只記下來
        solid_checks, solid_notes, where = {}, ["3D 視圖沒有檢查:offscreen 沒有 RHI(CI 請用 xvfb)"], "略過"
    steps.append(f"3D 視圖({where}):{round(time.monotonic() - solid_started, 1)} 秒")
    steps.append(f"第 38 代加的檢查共 {round(time.monotonic() - more_started, 1)} 秒")
    steps += walk_notes + solid_notes
    expected = [p for p in PAGES if p != "process"]
    checks = {
        "noQmlWarnings": not warnings,
        "foundFindings": len(result.findings) > 0,
        "secretsFound": any(r.startswith(("SEC", "B105")) for r in rules),
        "ruffRan": tools.get("ruff") == "ran",
        "banditRan": tools.get("bandit") == "ran",
        "selfCheck": bool(result.extra.get("selfCheck", {}).get("ok")),
        "allPages": shown == expected,
        **loop_checks,
        **solid_checks,
        **walk_checks,
        **_packaging_checks(),
    }
    engine.deleteLater()
    app.processEvents()
    store.engine.dispose()
    return {"ok": all(checks.values()), "checks": checks, "steps": steps, "warnings": warnings[:50],
            "findings": len(result.findings), "rules": rules, "tools": tools, "pages": shown}
