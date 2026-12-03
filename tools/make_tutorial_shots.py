"""教學頁的實際截圖:用樣本專案 demo_shop 把整套流程真的跑一遍,每一步拍一張 Argus 的畫面。

流程:打開樣本專案 → 快速檢測 → 總覽 → 問題 → 可信度 → 匯出修改包(工作單與回報範本)
→ 模擬 AI 代理照工作單修改樣本、填好回報 → 匯入回報、套用 → 再檢測確認 → 歷史 → 設定。
樣本解壓在 --home 指的資料夾(不是使用者的資料),畫面上看得到的路徑也只有那個資料夾。

用法:python tools/make_tutorial_shots.py --home C:\\ArgusData\\tutorial --lang zh_TW en zh_CN
輸出:ui/CodeReviewContent/images/tutorial/<語言>/*.jpg 與 worksheet.md(工作單的開頭,教學頁直接顯示)
英文介面匯出的是英文的修改包(第 36 代起),所以英文的 worksheet.md 是英文的,模擬的回報也用英文填。
要在真的視窗上拍(不要設 QT_QPA_PLATFORM=offscreen):offscreen 找不到微軟正黑體 UI,字會換成 Bahnschrift,3D 也畫不出來。
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ui" / "CodeReviewContent" / "images" / "tutorial"
SIZE = (1440, 900)
SAVE = (1200, 750)

FIXED_API = '''import os
import subprocess

from flask import Flask, abort, request

from shop import repo, service

app = Flask(__name__)
EXPORTS = "/var/exports"


@app.route("/orders")
def list_orders():
    status = request.args.get("status")
    conn = service.connect()
    cur = conn.cursor()
    cur.execute("SELECT id, total FROM orders WHERE status = ?", (status,))
    return {"orders": cur.fetchall()}


@app.route("/export/<name>")
def export(name):
    path = os.path.realpath(os.path.join(EXPORTS, name))
    if not path.startswith(EXPORTS + os.sep):
        abort(400)
    with open(path, encoding="utf-8") as handle:
        return handle.read()


@app.route("/ping")
def ping():
    host = request.args.get("host", "")
    if not host.replace(".", "").replace("-", "").isalnum():
        abort(400)
    return subprocess.check_output(["ping", "-c", "1", host], timeout=10)


@app.route("/users/<user_id>")
def show_user(user_id):
    user_id = int(user_id)
    conn = service.connect()
    cur = conn.cursor()
    cur.execute("SELECT id, email FROM users WHERE id = ?", (user_id,))
    repo.log(conn, "viewed user")
    return {"user": cur.fetchone()}
'''
FIXED_CONFIG = '''import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///shop.db")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
AWS_ACCESS_KEY = os.environ.get("AWS_ACCESS_KEY_ID", "")
'''
# 模擬的 AI 代理怎麼回報每一種問題(依問題標題的關鍵字);沒有對到的填「不值得修改」或「未處理」
REPLY_FIXED = {
    "SQL": ("外部輸入用字串格式化組進 SQL", "改用參數化查詢(? 佔位符),值以參數傳入", "shop/api.py:17、shop/api.py:44",
            '- cur.execute("SELECT id, total FROM orders WHERE status = \'%s\'" % status)\n'
            '+ cur.execute("SELECT id, total FROM orders WHERE status = ?", (status,))'),
    "B608": ("同上:SQL 用字串組出來", "改用參數化查詢", "shop/api.py:17",
             '- cur.execute("... %s" % status)\n+ cur.execute("... ?", (status,))'),
    "B602": ("shell=True 加上外部輸入", "改成清單形式的參數,不經過殼層,並檢查 host 只含英數字、點與減號", "shop/api.py:31-34",
             '- subprocess.check_output("ping -c 1 " + host, shell=True)\n'
             '+ subprocess.check_output(["ping", "-c", "1", host], timeout=10)'),
    "系統指令": ("外部輸入直接組成系統指令", "不經過殼層、檢查 host 的字元", "shop/api.py:31-34",
             '- subprocess.check_output("ping -c 1 " + host, shell=True)\n'
             '+ subprocess.check_output(["ping", "-c", "1", host], timeout=10)'),
    "system command": ("External input built into a shell command", "No shell; host checked to letters, digits, dots and dashes",
                       "shop/api.py:31-34", '- subprocess.check_output("ping -c 1 " + host, shell=True)\n'
                       '+ subprocess.check_output(["ping", "-c", "1", host], timeout=10)'),
    "逾時": ("check_output 沒有逾時", "加上 timeout=10", "shop/api.py:34", '+ ..., timeout=10)'),
    "timeout": ("check_output had no timeout", "Added timeout=10", "shop/api.py:34", '+ ..., timeout=10)'),
    "AWS": ("金鑰寫在程式裡", "改成從環境變數讀取,並請管理者作廢這把金鑰", "shop/config.py:5",
            '- AWS_ACCESS_KEY = "AKIA..."\n+ AWS_ACCESS_KEY = os.environ.get("AWS_ACCESS_KEY_ID", "")'),  # argus: ignore[SEC001] 模擬回報裡修改前後的示意,不是金鑰
    "密碼": ("密碼寫在程式裡", "改成從環境變數讀取", "shop/config.py:4",
           '- ADMIN_PASSWORD = "..."\n+ ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")'),
    "B105": ("密碼寫在程式裡", "改成從環境變數讀取", "shop/config.py:4",
             '- ADMIN_PASSWORD = "..."\n+ ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")'),
    "Password": ("Password written in the code", "Read it from an environment variable", "shop/config.py:4",
                 '- ADMIN_PASSWORD = "..."\n+ ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")'),
    "檔案路徑": ("外部輸入直接當成檔案路徑", "用 realpath 正規化,確認還在 /var/exports 底下", "shop/api.py:21-26",
             '- path = os.path.join("/var/exports", name)\n+ path = os.path.realpath(os.path.join(EXPORTS, name))'),
    "file path": ("External input used as a file path", "Normalised with realpath and checked it stays under /var/exports",
                  "shop/api.py:21-26", '- path = os.path.join("/var/exports", name)\n'
                  '+ path = os.path.realpath(os.path.join(EXPORTS, name))'),
    "編碼": ("open 沒有指定編碼", "加上 encoding=\"utf-8\"", "shop/api.py:25", '+ open(path, encoding="utf-8")'),
    "encoding": ("open had no encoding", "Added encoding=\"utf-8\"", "shop/api.py:25", '+ open(path, encoding="utf-8")'),
}


# 教學每一步的標註框:從截圖當下畫面上元件的實際位置算(第 34 代),不用手填座標;
# 視窗大小、DPI、語言(英文的字比較長)不同,框都跟著元件走。
# 每一項是幾個條件,畫面上符合任一條件的元件合起來就是框:
#   ("cls", 類別, {範圍})  類別名稱一樣,而且在範圍裡(比例 0–1,x0、y0、x1、y1)
#   ("obj", objectName)    objectName 一樣
#   ("text", 原文)          按鈕或文字的字和原文一樣(原文是繁體中文,依語言換成那個語言的字)
SIDE = (0.17, 0.0, 1.0, 1.0)              # 側邊欄右邊的內容區
AREA_SPEC: dict[str, list] = {
    "01-projects": [("text", "新增專案", (0.5, 0.0, 1.0, 0.15))],
    "02-launch": [("text", "檢測方式", (0.6, 0.15, 1.0, 0.3)), ("cls", "ActionButton", (0.6, 0.8, 1.0, 1.0))],
    "02-launch#cli": [("text", "複製命令列", SIDE), ("text", "複製 CI 設定", SIDE)],
    "03-scanning": [("cls", "QQuickRectangle", (0.55, 0.19, 0.62, 0.21))],          # 上方的進度與八個階段
    "04-overview": [("cls", "Reveal", SIDE)],
    "04-overview#share": [("text", "HTML 報告", (0.5, 0.0, 1.0, 0.12)), ("text", "複製摘要", (0.5, 0.0, 1.0, 0.12))],
    "05-findings": [("cls", "FindingRow", SIDE), ("cls", "FindingDetail", SIDE)],
    "06-trust": [("cls", "Card", SIDE)],
    "07-fixpack": [("cls", "WorkflowStrip", SIDE)],
    "08-import": [("text", "修改回報的確認結果", (0.0, 0.0, 1.0, 0.2)), ("text", "套用", (0.5, 0.8, 1.0, 1.0))],
    "09-verify": [("cls", "Reveal", SIDE)],
    "10-history": [("cls", "Card", (0.17, 0.2, 1.0, 0.5)), ("cls", "Card", (0.17, 0.45, 0.6, 1.0))],
    "11-settings": [("cls", "AbstractButton", (0.35, 0.15, 0.9, 0.55))],
    "12-features": [("cls", "Field", SIDE), ("cls", "AbstractButton", (0.17, 0.3, 0.62, 1.0))],
    "13-checks": [("cls", "AbstractButton", (0.17, 0.2, 1.0, 1.0))],
    "14-architecture": [("cls", "Field", (0.17, 0.1, 0.6, 0.2)), ("cls", "Segmented", (0.5, 0.1, 1.0, 0.2)),
                        ("cls", "AbstractButton", (0.19, 0.25, 0.75, 0.95))],
    "15-dataflow": [("cls", "FlowMap", SIDE)],
    "16-database": [("obj", "schemaSolid")],
    "17-trial": [("cls", "Segmented", (0.3, 0.1, 1.0, 0.2)), ("cls", "Txt", (0.17, 0.14, 0.37, 0.2)),
                 ("text", "隨機抽樣", (0.6, 0.1, 1.0, 0.2)), ("text", "重新抽樣", (0.6, 0.1, 1.0, 0.2))],
    "18-ask": [("obj", "askReadyNote"), ("cls", "Field", SIDE), ("cls", "AbstractButton", (0.17, 0.3, 0.9, 0.75))],
    "19-usage": [("cls", "Card", (0.17, 0.13, 1.0, 0.9)), ("cls", "QQuickRectangle", (0.18, 0.14, 0.99, 0.24))],
    "20-project-settings": [("cls", "Card", (0.17, 0.1, 0.8, 0.5))],
    "21-control": [("obj", "controlSort"), ("obj", "controlRow"), ("cls", "AbstractButton", (0.17, 0.3, 0.4, 0.4))],
    "22-knowledge": [("cls", "Segmented", SIDE), ("cls", "LanguageBoard", SIDE)],
    "23-about": [("obj", "languageButtons"), ("obj", "feedbackButtons")],
}


def _translate(lang: str):
    """原文(繁體中文)換成截圖那個語言的字:English 查 ui/i18n/en.json,简体中文用 OpenCC。"""
    import json

    if lang == "en":
        table = json.loads((ROOT / "ui" / "i18n" / "en.json").read_text(encoding="utf-8"))
        return lambda text: table.get(text, text)
    if lang == "zh_CN":
        sys.path.insert(0, str(ROOT / "src"))
        from codereview.desktop.sentences import translate

        return lambda text: translate(text, "zh_CN")
    return lambda text: text


def _inside(item: dict, box: tuple) -> bool:
    cx, cy = item["x"] + item["w"] / 2, item["y"] + item["h"] / 2
    return box[0] <= cx <= box[2] and box[1] <= cy <= box[3]


def areas_from(items: dict[str, list], lang: str) -> dict[str, list]:
    tr = _translate(lang)
    out = {}
    for key, rules in AREA_SPEC.items():
        found = []
        for rule in rules:
            kind, value = rule[0], rule[1]
            box = rule[2] if len(rule) > 2 else SIDE
            for item in items.get(key.split("#")[0], []):
                if kind == "cls" and item["cls"] == value and _inside(item, box):
                    found.append(item)
                elif kind == "obj" and item["obj"] == value:
                    found.append(item)
                elif kind == "text" and item["text"].strip() == tr(value) and _inside(item, box):
                    found.append(item)
        if not found:
            continue
        pad = 0.004
        x0 = max(0.0, min(i["x"] for i in found) - pad)
        y0 = max(0.0, min(i["y"] for i in found) - pad)
        x1 = min(1.0, max(i["x"] + i["w"] for i in found) + pad)
        y1 = min(1.0, max(i["y"] + i["h"] for i in found) + pad)
        out[key] = [round(x0, 4), round(y0, 4), round(x1 - x0, 4), round(y1 - y0, 4)]
    return out


# 英文介面的修改包是英文的(第 36 代起):模擬的代理也用英文回報;問題標題是英文的,用英文的關鍵字對
REPLY_FIXED_EN = {
    "SQL": ("External input was formatted into the SQL string", "Parameterised query (? placeholder), value passed as a parameter",
            "shop/api.py:17, shop/api.py:44", REPLY_FIXED["SQL"][3]),
    "B608": ("Same as above: SQL built from a string", "Parameterised query", "shop/api.py:17", REPLY_FIXED["B608"][3]),
    "B602": ("shell=True with external input", "List arguments without a shell; host checked to letters, digits, dots and dashes",
             "shop/api.py:31-34", REPLY_FIXED["B602"][3]),
    "system command": REPLY_FIXED["system command"],
    "timeout": REPLY_FIXED["timeout"],
    "AWS": ("Key written in the code", "Read it from an environment variable; asked the admin to revoke this key",
            "shop/config.py:5", REPLY_FIXED["AWS"][3]),
    "Password": REPLY_FIXED["Password"],
    "password": REPLY_FIXED["Password"],
    "B105": REPLY_FIXED["Password"],
    "file path": REPLY_FIXED["file path"],
    "encoding": REPLY_FIXED["encoding"],
}
# 回報範本的欄位與結論(兩種語言):(未處理, 已修正, 不值得修改, 根本原因, 怎麼改, 修改的檔案, 測試, 理由, 還有的風險, 開工確認, 代理, 完成時間)
REPORT_WORDS = {
    "zh_TW": ("- 結論:未處理", "- 結論:已修正", "- 結論:不值得修改", "- 根本原因:", "- 怎麼改:", "- 修改的檔案:",
              "- 測試:", "- 理由:", "- 還有的風險:", "- 開工確認:", "- 代理:", "- 完成時間:"),
    "en": ("- Conclusion: Not handled", "- Conclusion: Fixed", "- Conclusion: Won't fix", "- Root cause:", "- Fix approach:",
           "- Files changed:", "- Tests:", "- Reason:", "- Remaining risk:", "- Start confirmed:", "- Agent:", "- Finished:"),
}
REPORT_TEXT = {
    "zh_TW": ("python -m pytest → 6 passed;新增 test_orders_rejects_injection", "無",
              "不影響任何功能,只是寫法提醒;要改得動到好幾個呼叫端,目前沒有測試能證明改完行為不變。"),
    "en": ("python -m pytest -> 6 passed; added test_orders_rejects_injection", "none",
           "No effect on behaviour, only a style note; fixing it touches several callers and no test proves the behaviour stays the same."),
}


def fill_report(template: str, lang: str = "zh_TW") -> str:
    """模擬 AI 代理:照工作單改好之後,把每個任務的結果填進回報範本(英文介面的範本是英文的)。"""
    lang = "en" if lang == "en" else "zh_TW"
    (todo, fixed, wontfix, cause_k, how_k, files_k, tests_k, reason_k, risk_k,
     start_k, agent_k, done_k) = REPORT_WORDS[lang]
    tests, risk, reason = REPORT_TEXT[lang]
    replies = REPLY_FIXED_EN if lang == "en" else REPLY_FIXED
    sep = " " if lang == "en" else ""                 # 英文的欄位冒號後面空一格

    def put(block: str, key: str, value: str) -> str:
        return block.replace(f"{key}\n", f"{key}{sep}{value}\n")

    out = []
    for block in re.split(r"(?=^## T\d{3})", template, flags=re.M):
        match = re.search(r"<!-- (.*?)-->", block)
        title = match.group(1) if match else ""
        reply = next((v for k, v in replies.items() if k in title), None)
        if block.startswith("## T") and reply:
            cause, how, files, diff = reply
            block = block.replace(todo, fixed).replace("```diff\n```", f"```diff\n{diff}\n```")
            for key, value in ((cause_k, cause), (how_k, how), (files_k, files), (tests_k, tests), (risk_k, risk)):
                block = put(block, key, value)
        elif block.startswith("## T"):
            block = put(put(block.replace(todo, wontfix), reason_k, reason), risk_k, risk)
        out.append(block)
    text = "".join(out)
    text = re.sub(rf"^{re.escape(start_k)}.*", f"{start_k}{sep}2026-12-01 10:05", text, flags=re.M)
    text = re.sub(rf"^{re.escape(agent_k)}.*", f"{agent_k}{sep}Claude Code", text, flags=re.M)
    return re.sub(rf"^{re.escape(done_k)}.*", f"{done_k}{sep}2026-12-01 10:40", text, flags=re.M)


def shoot(lang: str, home: Path) -> None:
    if home.exists():
        shutil.rmtree(home)
    home.mkdir(parents=True)
    # 樣本很小:記憶體保護只留 200 MB,這台電腦同時在做別的事時檢測也不會被擋下(擋下的畫面會出現程式的追蹤)
    env = {**os.environ, "CODEREVIEW_HOME": str(home), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "CODEREVIEW_MEMORY_RESERVE_MB": "200",
           "CODEREVIEW_LANG": lang, "PYTHONIOENCODING": "utf-8"}
    subprocess.run([sys.executable, __file__, "--child", lang, "--home", str(home)], env=env, check=True)


def child(lang: str, home: Path) -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from PySide6.QtCore import QCoreApplication, Qt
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
    target = OUT / lang
    target.mkdir(parents=True, exist_ok=True)

    def pump(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)

    dumps: dict[str, list] = {}
    leaks: list[str] = []

    def visible_items() -> list[dict]:
        """畫面上看得到的元件:類別、objectName、文字、在視窗裡的位置(比例 0–1)。"""
        out = []
        root = window.contentItem()
        while root.parentItem() is not None:          # 從最上層走:對話框在 Overlay 裡,不在 contentItem 底下
            root = root.parentItem()
        W, H = window.width(), window.height()

        def walk(item, depth):
            if not item.isVisible() or item.opacity() < 0.05 or depth > 60:
                return
            pos = item.mapToItem(root, 0, 0)
            w, h = item.width(), item.height()
            if w > 4 and h > 4 and pos.x() < W and pos.y() < H and pos.x() + w > 0 and pos.y() + h > 0:
                text = item.property("text") if item.metaObject().indexOfProperty("text") >= 0 else ""
                out.append({"cls": item.metaObject().className().split("_QML")[0], "obj": item.objectName(),
                            "text": text if isinstance(text, str) else "", "depth": depth,
                            "x": round(pos.x() / W, 4), "y": round(pos.y() / H, 4), "w": round(w / W, 4), "h": round(h / H, 4)})
            for child in item.childItems():
                walk(child, depth + 1)

        walk(root, 0)
        return out

    def shot(name: str, wait: float = 2.5) -> None:
        pump(wait)
        image = window.grabWindow().scaled(*SAVE, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        image.save(str(target / f"{name}.jpg"), "JPG", 82)
        dumps[name] = visible_items()
        # 畫面上不能出現這台電腦的資料:Argus 原始碼的位置、使用者資料夾(例如檢測失敗時的程式追蹤)
        private = [str(ROOT), str(Path.home())]
        leaks.extend(f"{name}: {item['text'][:80]!r}" for item in dumps[name]
                     if any(p.lower() in item["text"].lower() for p in private))

    def wait_scan() -> None:
        for _ in range(900):
            pump(0.2)
            if backend._worker is None:
                break
        pump(2)

    pump(3)
    backend.setPage("projects")
    shot("01-projects")
    backend.openSampleProject()
    shot("02-launch", 4)
    backend.startScan("quick")
    # 等到第三個階段(架構圖)才拍:前兩個階段還在找檔案,網狀圖是空的;樣本很小,整個檢測只要幾秒
    for _ in range(200):
        pump(0.05)
        if backend.property("stageIndex") >= 2 or backend._worker is None:
            break
    shot("03-scanning", 0.3)
    wait_scan()
    backend.setPage("overview")
    shot("04-overview", 4)
    backend.setPage("findings")
    pump(1.5)
    if backend.property("findingCount") or backend._rows:
        backend.selectFinding(0)
    shot("05-findings", 3)
    backend.setPage("trust")
    shot("06-trust", 3)
    # 匯出修改包:工作單與回報範本(和按「匯出這一批」寫出來的一樣)
    out = home / "fixpack"
    out.mkdir()
    rows, _later = backend._first_batch(backend._exportable(backend._plan_rows()))
    sheet = out / "demo_shop_fixpack.md"
    template = Path(backend.write_fix_plan(str(sheet), rows))
    text = sheet.read_text(encoding="utf-8")
    head = text[:text.index("\n---", text.index("| T0"))] if "| T0" in text else text[:3000]
    (target / "worksheet.md").write_text(head.strip() + "\n", encoding="utf-8", newline="\n")
    backend.setPage("findings")
    shot("07-fixpack", 3)
    # 模擬 AI 代理:照工作單改樣本、填好回報
    root = Path(backend._project_path)
    (root / "shop" / "api.py").write_text(FIXED_API, encoding="utf-8")
    (root / "shop" / "config.py").write_text(FIXED_CONFIG, encoding="utf-8")
    # 照工作單指定的檔名存(英文介面是 demo_shop_report_<批次>.md),對話框才不會多一條「檔名不對」的提醒
    report = out / (backend.report_name(backend._last_batch) or "demo_shop_report.md")
    report.write_text(fill_report(template.read_text(encoding="utf-8"), lang), encoding="utf-8")
    # 和按「匯入回報」一樣在背景讀檔與確認(第 37 代),做完才打開對話框
    if backend.start_fix_report_import(str(report)):
        for _ in range(300):
            pump(0.1)
            if getattr(backend, "_job", None) is None:
                break
    else:
        backend.load_fix_report(str(report))
    shot("08-import", 3)
    backend.applyFixReport()
    pump(2)
    backend.closeFixReport()
    backend.startVerifyScan()                       # 回報套用後按「重新檢測」:確認修改的檢測
    pump(1)
    if backend._worker is None:
        backend.startScan("quick")
    wait_scan()
    backend.setPage("overview")
    shot("09-verify", 4)
    backend.setPage("history")
    shot("10-history", 3)
    # 各頁深入、專案與團隊
    for name, show in (("12-features", "features"), ("13-checks", "checks"), ("14-architecture", "architecture"),
                       ("15-dataflow", "dataflow"), ("16-database", "database"), ("17-trial", "trial"), ("18-ask", "ask"),
                       ("19-usage", "usage"), ("20-project-settings", "project-settings")):
        backend.setPage(show)
        if show == "trial":                 # 測試頁:真的抽樣並執行(樣本的程式,在副本裡跑),畫面才不是空的
            # 抽樣是隨機的:抽到跑得通的函式才拍(失敗的會印出程式追蹤,裡面有 Argus 安裝在這台電腦的路徑),最多抽五次
            for _attempt in range(5):
                pump(1)
                backend.sampleTrials(5, False)
                pump(1)
                backend.runAllTrials()
                for _ in range(300):
                    pump(0.2)
                    if (backend.property("trustRequest") or {}).get("kind"):
                        backend.trustProject()
                    if backend._worker is None and backend.property("trialBusy") is not True:
                        break
                pump(2)
                rows = backend.property("trialRows") or []
                good = next((r for r in rows if r.get("worst") == "pass"), None)
                if good:
                    backend.selectTrial(good["symbol"])
                    break
        shot(name, 3.5)
    backend.showControl()
    shot("21-control", 3)
    backend.showKnowledge()
    shot("22-knowledge", 3)
    backend.setPage("settings")
    pump(1.5)
    page = next((o for o in window.findChildren(QQuickItem)
                 if "SettingsPage" in o.metaObject().className() and o.metaObject().indexOfProperty("section") >= 0), None)
    if page is not None:
        page.setProperty("section", "ai")
    shot("11-settings", 2)
    if page is not None:
        page.setProperty("section", "about")
    shot("23-about", 2)
    import json

    (home / "items.json").write_text(json.dumps(dumps, ensure_ascii=False), encoding="utf-8")
    (target / "areas.json").write_text(json.dumps(areas_from(dumps, lang), ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                                         newline="\n")
    if leaks:
        print("畫面上看得到這台電腦的路徑,截圖不能用:", *leaks[:10], sep="\n")
        raise SystemExit(1)
    print("ok", lang, sorted(p.name for p in target.iterdir()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", required=True, help="an empty folder for the sample and its data (not your real data)")
    parser.add_argument("--lang", nargs="+", default=["zh_TW", "en", "zh_CN"])
    parser.add_argument("--child", default="")
    parser.add_argument("--areas-only", action="store_true", help="recompute areas.json from the saved items.json")
    args = parser.parse_args()
    if args.areas_only:
        import json

        for lang in args.lang:
            items = json.loads((Path(args.home) / lang / "items.json").read_text(encoding="utf-8"))
            (OUT / lang / "areas.json").write_text(json.dumps(areas_from(items, lang), ensure_ascii=False, indent=1) + "\n",
                                                   encoding="utf-8", newline="\n")
        return 0
    if args.child:
        child(args.child, Path(args.home))
        return 0
    for lang in args.lang:
        shoot(lang, Path(args.home) / lang)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
