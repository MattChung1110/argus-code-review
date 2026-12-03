"""辨識專案的架構型態:這個資料夾裡有幾個可以獨立部署的單位。

這套工具的架構圖只畫「同一個單位裡的匯入關係」。如果專案是多個服務、或前後端分開,
服務之間是用 HTTP 或訊息佇列溝通的,那些呼叫不會出現在圖上。這裡的目的是把這件事明講:
認出有幾個單位、判斷型態、列出判斷的依據,讓使用者知道圖沒有涵蓋什麼。
"""
from __future__ import annotations

import re
from collections import defaultdict

# 一個資料夾裡出現這些檔案,就算一個可以獨立建置或部署的單位
MARKERS = {
    "pyproject.toml": "Python 套件", "setup.py": "Python 套件", "requirements.txt": "Python 應用程式",
    "package.json": "Node.js 專案", "pom.xml": "Java(Maven)專案", "build.gradle": "Java(Gradle)專案",
    "build.gradle.kts": "Java(Gradle)專案", "go.mod": "Go 模組", "Cargo.toml": "Rust 專案",
    "composer.json": "PHP 專案", "Gemfile": "Ruby 專案", "Dockerfile": "容器",
}
SKIPPED_FOLDERS = ("node_modules", ".venv", "venv", "dist", "build", ".git")
FRONTEND = re.compile(r'"(?:react|vue|@angular/core|svelte|next|nuxt|vite)"\s*:')
MESSAGING = re.compile(r"\b(?:kafka|rabbitmq|pika|celery|nats|pubsub|sqs|eventbridge|amqp|MassTransit|"
                       r"KafkaTemplate|RabbitTemplate|ServiceBus|bullmq)\b", re.I)
STYLE_LABELS = {
    "monolith": "單體:一個可以部署的單位",
    "frontend_backend": "前後端分離:前端與後端是分開的單位",
    "multi_service": "多個服務:好幾個可以獨立部署的單位",
    "event_driven": "事件驅動:服務之間用訊息佇列溝通",
    "library": "函式庫或腳本:沒有找到可部署的單位",
}


def _marker_folders(root):
    """專案裡有建置或部署設定檔的資料夾:[(相對路徑,根目錄是空字串;種類)]。

    目錄樹只走一次,而且不走進套件與建置的資料夾(node_modules 可能有幾萬個檔案)。
    只看專案裡面的路徑:專案本身放在叫 build、dist 的資料夾底下時不受影響。
    """
    import os
    from pathlib import Path

    from codereview.discovery import prune_default

    found = []
    for folder, dirnames, filenames in os.walk(root):
        prune_default(folder, dirnames)              # 第 38 代:.claude/worktrees 這類複本裡的部署設定不算專案的部署單位
        dirnames[:] = [d for d in dirnames if d not in SKIPPED_FOLDERS]
        relative = Path(folder).relative_to(root).as_posix()
        found += [("" if relative == "." else relative, MARKERS[name]) for name in filenames if name in MARKERS]
    return found


def _compose_services(text: str) -> int:
    """docker-compose 檔案的 services: 底下有幾個服務(縮排兩格、以冒號結尾的那幾行)。"""
    count, inside, indent = 0, False, None
    for line in text.splitlines():
        if not inside:
            inside = re.match(r"services:\s*$", line) is not None
        elif not line.strip() or line.lstrip().startswith("#"):
            continue                                 # 空行、註解(最左邊的 # 資料庫 也是)不算結束
        elif line[0] not in " \t":
            break                                    # 回到最左邊:services 這一段結束了
        else:
            # 第一個服務的縮排(兩格或四格都可以)就是服務那一層;更深的是服務裡的設定
            match = re.match(r"([ \t]+)[\w.-]+:\s*$", line)
            if match and indent is None:
                indent = match.group(1)
            if match and match.group(1) == indent:
                count += 1
    return count


def _style(units: list[dict], deployable: list[dict], frontend: bool, messaging: bool, services: int,
           front_dirs: set[str] | None = None) -> str:
    """架構的型態:函式庫、單體、前後端、多個服務、事件驅動。front_dirs:有前端框架的 package.json 所在的資料夾。"""
    if front_dirs is None:                           # 不知道哪個是前端:沿用舊的判斷(Node.js 都當成前端)
        backend_units = [u for u in deployable if "Node.js" not in u["kind"] or len(deployable) == 1]
    else:                                            # React 前端加 Express 後端:後端的 Node.js 單位也是後端
        backend_units = [u for u in deployable if u["path"] not in front_dirs or len(deployable) == 1]
    if not units:
        return "library"
    if messaging and (len(deployable) > 1 or services > 1):
        return "event_driven"
    if len(deployable) > 2 or services > 2:
        return "multi_service"
    if frontend and len(deployable) >= 2 and backend_units:
        return "frontend_backend"
    if len(deployable) == 2:
        return "multi_service"
    return "monolith"


def _limits(style: str, messaging: bool) -> list[str]:
    """這種架構下,圖上沒有涵蓋什麼。"""
    limits = []
    if style in ("multi_service", "frontend_backend", "event_driven"):
        limits.append("架構圖與網狀圖只畫每個單位內部的匯入關係。單位之間用 HTTP 呼叫的地方不會畫成連線。")
    if messaging:
        limits.append("透過訊息佇列傳遞的資料不會出現在資料流分析裡:發送端與接收端被當成沒有關係。")
    if style not in ("library", "monolith"):
        limits.append("循環依賴的檢查只看得到程式之間的匯入,看不到服務之間互相呼叫形成的循環。")
    return limits


def _units(root, files: list) -> list[dict]:
    """有建置或部署設定的資料夾,與每個資料夾裡有幾個檔案。"""
    kinds: dict[str, set[str]] = defaultdict(set)
    for folder, kind in _marker_folders(root):
        kinds[folder].add(kind)
    per_folder: dict[str, int] = defaultdict(int)
    for f in files:
        folder = max((u for u in kinds if u == "" or f.path.startswith(u + "/")), key=len, default=None)
        if folder is not None:
            per_folder[folder] += 1
    units = [{"path": path or "(專案根目錄)", "kind": "、".join(sorted(k)), "files": per_folder.get(path, 0)}
             for path, k in sorted(kinds.items())]
    return units


def _signals(units: list[dict], sources: dict[str, str]) -> tuple[list[str], list[str], int, list[str]]:
    """判斷的依據:(說明, 前端的 package.json, docker-compose 的服務數, 用到訊息佇列的檔案)。"""
    signals = [f"找到 {len(units)} 個有建置或部署設定的資料夾:" + "、".join(u["path"] for u in units[:8])
               + ("…" if len(units) > 8 else "")] if units else ["沒有找到 pyproject、package.json、Dockerfile 這類設定檔。"]
    frontend = [path for path, text in sources.items()
                if path.endswith("package.json") and FRONTEND.search(text)]
    if frontend:
        signals.append("前端框架:" + "、".join(frontend[:3]))
    compose = [path for path in sources if re.search(r"(?:^|/)(?:docker-)?compose[^/]*\.ya?ml$", path)]
    services = 0
    for path in compose:
        services = max(services, _compose_services(sources[path]))
    if services:
        signals.append(f"docker-compose 定義了 {services} 個服務。")
    messaging = sorted({path for path, text in sources.items() if MESSAGING.search(text)})
    if messaging:
        signals.append(f"{len(messaging)} 個檔案用到訊息佇列:" + "、".join(messaging[:3]) + ("…" if len(messaging) > 3 else ""))

    return signals, frontend, services, messaging


def detect(root, files: list, sources: dict[str, str]) -> dict:
    """files:這次檢測的檔案(SourceFile);sources:檔案內容。

    回傳 {style, styleLabel, units:[{path, kind, files}], signals:[判斷的依據], limits:[圖上沒有涵蓋什麼]}。
    """
    from pathlib import Path

    units = _units(Path(root), files)
    # 只有容器檔、而且和別的單位在同一個資料夾的不另外算;子資料夾裡的才算獨立的單位
    # 根目錄自己有建置設定(例如 pyproject.toml 的後端,加上 web/ 的前端)時,它也是一個單位
    deployable = [u for u in units if u["path"] != "(專案根目錄)" or u["kind"] != "容器" or len(units) == 1] or units

    signals, frontend, services, messaging = _signals(units, sources)

    front_dirs = {path.rpartition("/")[0] or "(專案根目錄)" for path in frontend}
    style = _style(units, deployable, bool(frontend), bool(messaging), services, front_dirs)

    limits = _limits(style, bool(messaging))
    return {"style": style, "styleLabel": STYLE_LABELS[style], "units": units[:40], "signals": signals,
            "limits": limits}
