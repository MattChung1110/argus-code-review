"""維護功能(設定 → 關於):匯出診斷包、備份與還原、檢查新版本、AI 測試連線。

- 診斷包:給別人幫你查問題用。只有版本、環境、設定(金鑰不放)、異常紀錄、每一次執行的紀錄與錯誤記錄檔;
  不放任何程式碼、問題內容或專案的完整路徑(只放資料夾名稱)。
- 備份:檢測紀錄的資料庫(用 SQLite 的備份功能複製,開著程式也一致)、設定、自己加的知識庫方法。不放 AI 金鑰
  (金鑰用這個 Windows 帳號加密,換電腦也解不開,要重新貼一次)。
- 還原:先放到「等待還原」,下次啟動、資料庫還沒打開之前才換上;換之前把現在的資料庫另存一份。
- 檢查新版本:讀 GitHub Releases 的最新正式版(或設定的網址的 JSON),只讀不送任何資料。
- AI 測試連線:Claude 用「列出模型」的 API(不會產生費用),Ollama 用 /api/tags。
"""
from __future__ import annotations

import json
import platform
import shutil
import sqlite3
import sys
import time
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path, PureWindowsPath     # PureWindowsPath:反斜線與 / 都當分隔(共用資料庫裡可能有別的系統的路徑)

from codereview.storage.db import data_dir

PENDING = "restore_pending.db"


def _version() -> dict:
    from codereview import __version__, release_notes

    try:
        from PySide6 import __version__ as qt
    except ImportError:  # pragma: no cover
        qt = "?"
    return {"version": __version__, "build": release_notes.CURRENT["build"], "python": sys.version.split()[0],
            "pyside6": qt, "os": platform.platform(), "frozen": bool(getattr(sys, "frozen", False)),
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}


def export_diagnostics(out_path: Path | str, settings_values: dict, projects: list[dict]) -> Path:
    out = Path(out_path)
    home = data_dir()
    safe_settings = {k: v for k, v in settings_values.items() if "key" not in k.lower() and "token" not in k.lower()}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("version.json", json.dumps(_version(), ensure_ascii=False, indent=1))
        z.writestr("settings.json", json.dumps(safe_settings, ensure_ascii=False, indent=1))
        z.writestr("projects.json", json.dumps([{"name": PureWindowsPath(p.get("root_path", "")).name, "scans": p.get("scans", 0)}
                                                for p in projects], ensure_ascii=False, indent=1))
        logs = home / "logs"
        for name in ("incidents.jsonl", "fault.log"):
            if (logs / name).is_file():
                data = (logs / name).read_bytes()
                z.writestr(f"logs/{name}", data[-2_000_000:])           # 最後 2 MB 就夠
        for path in sorted(logs.glob("scan_*.log"))[-20:] if logs.is_dir() else []:
            z.writestr(f"logs/{path.name}", path.read_bytes()[-500_000:])
        z.writestr("README.txt", "Argus 診斷包:版本與環境、設定(不含金鑰)、異常紀錄、檢測執行的紀錄。不含任何程式碼或問題內容。\n")
    return out


def _copy_database(target: Path) -> None:
    """用 SQLite 的備份功能複製(程式開著、正在寫入也會是一致的一份)。"""
    source = data_dir() / "codereview.db"
    if not source.is_file():
        raise FileNotFoundError("找不到檢測紀錄的資料庫,請先完成一次檢測再備份。")
    # sqlite3 的 with 只會 commit 不會關閉連線;Windows 上沒關的檔案刪不掉,所以用 closing
    with closing(sqlite3.connect(str(source))) as src, closing(sqlite3.connect(str(target))) as dst:
        src.backup(dst)


def backup(out_path: Path | str) -> Path:
    out = Path(out_path)
    home = data_dir()
    temp = home / f"backup_{int(time.time())}.db"
    try:
        _copy_database(temp)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(temp, "codereview.db")
            for name in ("settings.json", "knowledge.json"):
                if (home / name).is_file():
                    z.write(home / name, name)
            z.writestr("version.json", json.dumps(_version(), ensure_ascii=False, indent=1))
    finally:
        temp.unlink(missing_ok=True)
    return out


def _check_backup_db(path: Path) -> None:
    """備份裡的資料庫要是完整的 SQLite 檔(integrity_check 是 ok),而且有 Argus 的資料表;不是就丟 ValueError。"""
    try:
        with closing(sqlite3.connect(str(path))) as check:
            status = check.execute("PRAGMA integrity_check").fetchone()
            tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"備份裡的資料庫讀不出來:{exc}") from exc
    if not status or status[0] != "ok" or not {"projects", "scans"} <= tables:
        raise ValueError("備份裡的資料庫不完整,或不是 Argus 的資料庫。")


def stage_restore(zip_path: Path | str) -> dict:
    """檢查備份檔,把資料庫放到「等待還原」;下次啟動時才換上。回傳備份的版本資訊。"""
    home = data_dir()
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        if "codereview.db" not in names:
            raise ValueError("這不是 Argus 的備份檔(裡面沒有 codereview.db)。")
        info = json.loads(z.read("version.json")) if "version.json" in names else {}
        pending = home / PENDING
        staging = home / (PENDING + ".tmp")
        try:
            # 先寫到暫存檔:檢查通過才換成正式的等待還原檔。檢查失敗或複製到一半失敗,下次啟動不能拿壞檔蓋掉資料庫
            with z.open("codereview.db") as src, open(staging, "wb") as dst:
                shutil.copyfileobj(src, dst)
            _check_backup_db(staging)
            for name in ("settings.json", "knowledge.json"):        # 上一次留下的還原檔不能和這次的混在一起
                (home / f"{name}.restore").unlink(missing_ok=True)
            for name in ("settings.json", "knowledge.json"):
                if name in names:
                    (home / f"{name}.restore").write_bytes(z.read(name))
            staging.replace(pending)
        except BaseException:
            staging.unlink(missing_ok=True)
            raise
    return info


def apply_pending_restore() -> str:
    """啟動時、資料庫打開之前呼叫:有等待還原的資料就換上(現在的另存一份)。回傳說明(沒有就是空字串)。"""
    home = data_dir()
    pending = home / PENDING
    if not pending.is_file():
        return ""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    current = home / "codereview.db"
    if current.is_file():
        shutil.copy2(current, home / f"codereview.before_restore_{stamp}.db")
    shutil.move(str(pending), str(current))
    for name in ("settings.json", "knowledge.json"):
        staged = home / f"{name}.restore"
        if staged.is_file():
            if (home / name).is_file():
                shutil.copy2(home / name, home / f"{name}.before_restore_{stamp}")
            shutil.move(str(staged), str(home / name))
    return f"已從備份還原;原本的資料存成 codereview.before_restore_{stamp}.db。"


def latest_release_url() -> str:
    """GitHub Releases 的最新正式版(不含草稿與預覽版)。"""
    from codereview import PROJECT_URL

    return PROJECT_URL.replace("https://github.com/", "https://api.github.com/repos/").rstrip("/") + "/releases/latest"


def version_key(version: str) -> tuple:
    """0.2.10 比 0.2.9 新;只比數字的部分(v 開頭、後面的 rc1 之類不算)。"""
    text = version.strip()[:40].lstrip("vV")
    head = ""
    for char in text:                       # 開頭連續的數字與點(不用正規表示式:輸入來自網路,不給卡死的機會)
        if not (char.isdigit() or char == "."):
            break
        head += char
    parts = [part for part in head.split(".") if part.isdigit()]
    return tuple(int(part) for part in parts)


def _from_github(data: dict) -> dict | None:
    """GitHub 的 releases/latest 回應:版本、下載這台電腦該用的檔案、發行說明。草稿與預覽版回傳 None。"""
    if data.get("draft") or data.get("prerelease"):
        return None
    from codereview.platform_info import pick_download, platform_tag

    assets = {a.get("name", ""): a.get("browser_download_url", "") for a in data.get("assets") or [] if isinstance(a, dict)}
    chosen = pick_download(list(assets), platform_tag(strict=False))
    page = str(data.get("html_url", ""))
    return {"version": str(data.get("tag_name", "")).lstrip("vV")[:20], "page": page[:500],
            "url": (assets.get(chosen) or page)[:500], "file": chosen or "", "notes": str(data.get("body") or "")[:2000]}


def check_update(url: str, current_build: int, timeout: float = 8.0, current_version: str = "") -> dict:
    """讀最新版本的資訊。url 空的時候讀 GitHub Releases 的最新正式版;也可以是 {version, build, url, notes} 的 JSON。
    只讀,不送出任何資料。回傳 {state: newer/latest/error, version, build, url(這台電腦該下載的檔案或發行頁),
    page(發行頁), notes, text}。"""
    import os
    import urllib.request

    from codereview import __version__

    current_version = current_version or __version__
    if os.environ.get("CODEREVIEW_OFFLINE"):
        return {"state": "error", "text": "現在是離線模式,不檢查新版本。"}
    from codereview.ai.providers import open_http

    target = url.strip() or latest_release_url()
    request = urllib.request.Request(target, headers={"Accept": "application/vnd.github+json, application/json",
                                                      "User-Agent": "Argus-update-check"})
    try:
        with open_http(request, timeout=timeout) as response:
            data = json.loads(response.read(500_000))
    except Exception as exc:  # noqa: BLE001 - 連不上、格式不對都只是告訴使用者
        return {"state": "error", "text": f"讀不到版本資訊({type(exc).__name__})。請確認這台電腦連得上網路,稍後再試。"}
    if not isinstance(data, dict):
        return {"state": "error", "text": "版本資訊的格式不對。"}
    if "tag_name" in data:
        info = _from_github(data)
        if info is None:
            return {"state": "latest", "version": current_version, "text": f"已經是最新的正式版({current_version})。"}
        newer = version_key(info["version"]) > version_key(current_version)
    else:
        try:
            build = int(data.get("build", 0))
        except (TypeError, ValueError):
            build = 0
        info = {"version": str(data.get("version", ""))[:20], "build": build, "url": str(data.get("url", ""))[:500],
                "page": str(data.get("url", ""))[:500], "file": "", "notes": str(data.get("notes", ""))[:2000]}
        newer = build > current_build if build else version_key(info["version"]) > version_key(current_version)
    if newer:
        return {**info, "state": "newer", "text": f"有新版本:{info['version']}(目前是 {current_version})。"}
    return {**info, "state": "latest", "text": f"已經是最新的正式版({current_version})。"}


def _model_names(client) -> list[str]:
    """帳號可以用的模型(分頁的清單全部拿完)。"""
    listed = client.models.list(limit=100)
    names = [m.id for m in listed.data]
    while getattr(listed, "has_next_page", lambda: False)():
        listed = listed.get_next_page()
        names += [m.id for m in listed.data]
    return names


def test_other(info: dict, api_key: str) -> dict:
    """OpenAI 相容的服務:只查模型清單(GET /models),不產生費用。回傳 {ok, text}。"""
    import os
    import urllib.error
    import urllib.request

    from codereview.ai.providers import open_http

    if os.environ.get("CODEREVIEW_OFFLINE") and not info.get("local"):
        return {"ok": False, "text": f"現在是離線模式,不連 {info['name']}。"}
    base = info["base_url"].rstrip("/")
    if info.get("kind") == "azure":
        url, headers = f"{base}/openai/models?api-version=2024-10-21", {"api-key": api_key}
    else:
        url, headers = f"{base}/models", ({"Authorization": f"Bearer {api_key}"} if api_key else {})
    try:
        with open_http(urllib.request.Request(url, headers=headers), timeout=10) as response:
            response.read(200_000)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return {"ok": False, "text": f"{info['name']} 拒絕了這把金鑰(HTTP {exc.code})。請確認金鑰沒有貼錯、也還有效。"}
        return {"ok": False, "text": f"{info['name']} 回應 HTTP {exc.code}。請確認網址:{base}"}
    except (OSError, ValueError) as exc:
        return {"ok": False, "text": f"連不上 {info['name']}({base}):{exc}。請確認網址與網路連線,或稍後再試。"}
    return {"ok": True, "text": f"連上了 {info['name']},金鑰可以使用。"}


def test_ai(provider: str, model: str, ollama_host: str) -> dict:
    """測試 AI 設定能不能用,不產生費用。回傳 {ok, text}。"""
    if provider in ("", "none"):
        return {"ok": False, "text": "還沒有選 AI。"}
    if provider == "ollama":
        from codereview.desktop.settings import ollama_models

        models = ollama_models(ollama_host, timeout=4.0)
        if models is None:
            return {"ok": False, "text": f"連不上 Ollama({ollama_host})。請確認 Ollama 已啟動。"}
        if model and model not in models:
            return {"ok": False, "text": f"連上了,但沒有 {model} 這個模型。已下載的:{'、'.join(models[:6]) or '沒有'}。"}
        return {"ok": True, "text": f"連上了,模型 {model or '(未選)'} 可以使用。"}
    if provider == "claude":
        import os

        if os.environ.get("CODEREVIEW_OFFLINE"):
            return {"ok": False, "text": "現在是離線模式,不連 Anthropic。"}
        try:
            import anthropic

            from codereview.ai import keystore

            key = "" if os.environ.get("ANTHROPIC_API_KEY") else keystore.load()
            client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
            names = _model_names(client)                              # 列出模型不會產生費用
        except Exception as exc:  # noqa: BLE001
            name = type(exc).__name__
            hint = ("金鑰不對或已失效,請重新貼上金鑰" if "Authentication" in name else "連不上 Anthropic,請確認網路與防火牆"
                    if "Connection" in name else f"{name},請稍後再試")
            return {"ok": False, "text": f"測試失敗:{hint}。改好之後再按一次「測試連線」。"}
        if model and names and model not in names:
            return {"ok": True, "text": f"金鑰可以用;但 {model} 不在這個帳號可以用的模型清單裡,請換一個模型。"}
        return {"ok": True, "text": "金鑰可以用(只查了模型清單,沒有產生費用)。"}
    return {"ok": False, "text": f"不認得的 AI:{provider}"}
