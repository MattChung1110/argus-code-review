"""從被檢測專案的 git 紀錄讀取:每個檔案近 90 天改了幾次、最近是誰改的。

只執行唯讀的 git log;專案不是 git 儲存庫或沒有安裝 git 時回傳空結果。
"""
from __future__ import annotations

import os
import re
from collections import Counter
from pathlib import Path

from codereview.analyzers.base import Runner, run_tool

# 第 16 代:被檢測的專案自己的 .git/config 可以設定 core.fsmonitor、core.pager、diff 的外部程式這類「執行一個指令」的選項;
# 打開別人的專案時,Argus 跑的 git 不能因此執行專案指定的程式。每一個 git 指令都先把這些關掉
SAFE_GIT = ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + (os.devnull),
            "-c", "core.pager=cat", "-c", "diff.external=", "-c", "core.sshCommand=", "-c", "protocol.allow=never",
            # 第 14 輪:git log 遇到有簽章的提交時,log.showSignature 會叫 gpg.program 驗簽章:一律關掉、程式換成不存在的
            "-c", "log.showSignature=false", "-c", "gpg.program=" + os.devnull, "-c", "gpg.ssh.program=" + os.devnull,
            "-c", "gpg.x509.program=" + os.devnull,
            "--no-pager"]
_LOG = [*SAFE_GIT, "-c", "core.quotepath=off", "log", "--no-merges", "--no-textconv", "--no-ext-diff", "--name-only"]


def read_history(root: Path, runner: Runner = run_tool) -> dict:
    """回傳 {"available": bool, "churn": {路徑: 次數}, "authors": {路徑: 最近修改者}}。"""
    inside = runner([*SAFE_GIT, "rev-parse", "--is-inside-work-tree"], root)
    if not inside or inside.strip() != "true":
        return {"available": False, "churn": {}, "authors": {}}
    prefix = (runner([*SAFE_GIT, "rev-parse", "--show-prefix"], root) or "").strip()

    def local(name: str) -> str | None:
        name = name.strip()
        if not name or (prefix and not name.startswith(prefix)):
            return None
        return name[len(prefix):]

    churn: Counter[str] = Counter()
    recent = runner([*_LOG, "--since=90.days", "--pretty=format:"], root) or ""
    for line in recent.splitlines():
        path = local(line)
        if path:
            churn[path] += 1

    authors: dict[str, str] = {}
    author = ""
    history = runner([*_LOG, "--since=2.years", "--pretty=format:@@%an"], root) or ""
    for line in history.splitlines():
        if line.startswith("@@"):
            author = line[2:].strip()
            continue
        path = local(line)
        if path and path not in authors:        # git log 由新到舊,第一次看到的就是最近修改者
            authors[path] = author
    return {"available": True, "churn": dict(churn), "authors": authors}


def hotspots(files: list[dict], limit: int = 10) -> list[dict]:
    """熱點 = 複雜度 × 變更頻率 × 問題密度(各自除以專案內的最大值)。

    files:[{path, loc, complexity, churn, weighted}];沒有 git 紀錄時變更頻率都當成 1。
    """
    if not files:
        return []
    top_complexity = max(f["complexity"] for f in files) or 1
    top_churn = max(f["churn"] for f in files) or 1
    density = {f["path"]: f["weighted"] / max(f["loc"], 1) for f in files}
    top_density = max(density.values()) or 1
    rows = []
    for f in files:
        score = (max(f["complexity"], 1) / top_complexity) * (max(f["churn"], 1) / top_churn) \
            * (density[f["path"]] / top_density)
        if score > 0:
            rows.append({"path": f["path"], "score": round(score, 3), "complexity": f["complexity"],
                         "churn": f["churn"], "weighted": f["weighted"], "author": f.get("author", "")})
    rows.sort(key=lambda r: (-r["score"], r["path"]))
    # 第 25 代:分數大於 0 但四捨五入成 0.0(問題很少的大專案)時,最高分也可能是 0,不能拿來除
    top = (rows[0]["score"] if rows else 0) or 1
    for row in rows:
        row["ratio"] = row["score"] / top
    return rows[:limit]


def _author_date(stamp: str, offset: str) -> str:
    """porcelain 的 author-time(UTC 秒數)加上 author-tz(+0800):用作者自己的時區算日期,和 git log --date=short 一樣。"""
    from datetime import datetime, timedelta, timezone

    match = re.fullmatch(r"([+-])(\d\d)(\d\d)", offset.strip())
    shift = timedelta(hours=int(match.group(2)), minutes=int(match.group(3))) if match else timedelta()
    zone = timezone(shift if not match or match.group(1) == "+" else -shift)
    return datetime.fromtimestamp(int(stamp), tz=zone).strftime("%Y-%m-%d")


def line_blame(root: Path, path: str, line: int, runner: Runner = run_tool) -> dict:
    """這一行最後是誰、什麼時候、在哪一個提交改的(git blame,唯讀)。
    回傳 {"author", "date"(YYYY-MM-DD), "summary", "commit"};不是 git 儲存庫、檔案沒有被追蹤或還沒提交時回傳 {}。"""
    if not path or line < 1:
        return {}
    text = runner([*SAFE_GIT, "-c", "core.quotepath=off", "blame", "--porcelain", "--no-textconv", "-L", f"{line},{line}",
                   "HEAD", "--", path], root)     # 指定 HEAD:不讀工作目錄的檔案,.gitattributes 的 clean filter 就不會被執行
    if not text:
        return {}
    first = text.splitlines()[0].split(" ")
    if not first or len(first[0]) < 7 or set(first[0]) == {"0"}:      # 還沒提交的行,commit 是全部 0
        return {}
    fields = dict(row.split(" ", 1) for row in text.splitlines()[1:] if " " in row and not row.startswith("\t"))
    try:
        date = _author_date(fields.get("author-time", "0"), fields.get("author-tz", "+0000"))
    except (ValueError, OSError):
        date = ""
    return {"author": fields.get("author", ""), "date": date, "summary": fields.get("summary", "")[:80],
            "commit": first[0][:8]}


def file_history(root: Path, path: str, limit: int = 5, runner: Runner = run_tool) -> list[dict]:
    """這個檔案最近幾次的提交(第 10 代的突變):[{commit, author, date, summary}],新的在前。唯讀的 git log。"""
    if not path or limit < 1:
        return []
    text = runner([*SAFE_GIT, "-c", "core.quotepath=off", "log", "--no-merges", "--no-textconv", "--no-ext-diff",
                   f"-n{int(limit)}", "--date=short",
                   "--format=%h%x1f%an%x1f%ad%x1f%s", "--", path], root)
    out = []
    for line in (text or "").splitlines():
        parts = line.split("\x1f")
        if len(parts) == 4 and parts[0]:
            out.append({"commit": parts[0][:10], "author": parts[1][:80], "date": parts[2][:10], "summary": parts[3][:100]})
    return out


def batch_commits(root: Path, batch: str, runner: Runner = run_tool, limit: int = 2000) -> dict[str, list[dict]]:
    """修改包的這一批在 git 裡的提交(第 17 代的突變,第 25 代轉正):照第 16 代建議的提交訊息
    「fix(<批次>/T001): …」找,回傳 {任務編號: [{commit, author, date, summary}]}。所有分支都找(代理可能還沒合併);
    唯讀的 git log,沒有 git、不是儲存庫或找不到時回傳空的。"""
    if not batch or not re.fullmatch(r"[\w-]+", batch):
        return {}
    text = runner([*SAFE_GIT, "-c", "core.quotepath=off", "log", "--all", "--no-merges", "--no-textconv", "--no-ext-diff",
                   f"-n{int(limit)}", "--date=short", "--fixed-strings", f"--grep=({batch}/T",
                   "--format=%h%x1f%an%x1f%ad%x1f%s"], root)
    found: dict[str, list[dict]] = {}
    pattern = re.compile(r"\(" + re.escape(batch) + r"/(T\d+)\)")
    for line in (text or "").splitlines():
        parts = line.split("\x1f")
        if len(parts) != 4 or not parts[0]:
            continue
        for task in dict.fromkeys(pattern.findall(parts[3])):
            found.setdefault(task, []).append({"commit": parts[0][:10], "author": parts[1][:80], "date": parts[2][:10],
                                               "summary": parts[3][:100]})
    return found


BASE_CANDIDATES = ("origin/main", "origin/master", "main", "master", "origin/develop", "develop")


def branch_changes(root: Path, base: str = "", runner: Runner = run_tool) -> dict:
    """這個分支(含還沒提交的修改)相對主要分支改了哪些檔案(第 18 代):只檢查這次 PR 會帶進去的。
    base 空的或 "auto":依序找 origin/main、origin/master、main、master…第一個找得到分岔點的。
    回傳 {base, mergeBase, paths(相對專案資料夾,只有現在還在的檔案), error}。唯讀的 git 指令。"""
    root = Path(root)
    inside = runner([*SAFE_GIT, "rev-parse", "--is-inside-work-tree"], root)
    if not inside or inside.strip() != "true":
        return _no_branch("", "這個資料夾不是 git 儲存庫,沒有分支可以比。")
    if base and base != "auto" and not re.fullmatch(r"[\w./@^~][\w./@^~-]{0,199}", base):    # 不能以 - 開頭(會被當成選項)
        return _no_branch(base, f"看不懂要比較的分支名稱:{base}")
    chosen, merge_base = _merge_base(root, base, runner)
    if not merge_base:
        wanted = base if base not in ("", "auto") else "、".join(BASE_CANDIDATES[:4])
        return _no_branch(base, f"找不到要比較的分支({wanted})。")
    return {"base": chosen, "mergeBase": merge_base[:12], "paths": _changed_since(root, merge_base, runner), "error": ""}


def _no_branch(base: str, error: str) -> dict:
    return {"base": base, "mergeBase": "", "paths": [], "error": error}


def _merge_base(root: Path, base: str, runner: Runner) -> tuple[str, str]:
    """(用哪個分支比, 分岔點的提交)。就在主要分支上時,分岔點是目前的提交,比的是還沒提交的修改。"""
    for ref in [base] if base and base != "auto" else list(BASE_CANDIDATES):
        found = (runner([*SAFE_GIT, "merge-base", ref, "HEAD"], root) or "").strip()
        if re.fullmatch(r"[0-9a-f]{40,64}", found):
            return ref, found
    return "", ""


def _changed_since(root: Path, merge_base: str, runner: Runner) -> list[str]:
    """分岔點之後改過、新增(含還沒提交、還沒加進 git)的檔案,相對專案資料夾;已經刪掉的不算。"""
    prefix = (runner([*SAFE_GIT, "rev-parse", "--show-prefix"], root) or "").strip()
    listed = (runner([*SAFE_GIT, "-c", "core.quotepath=off", "diff", "--name-only", "--no-renames", "--no-ext-diff",
                      "--no-textconv", merge_base, "--", "."], root) or "").splitlines()
    listed += (runner([*SAFE_GIT, "-c", "core.quotepath=off", "ls-files", "--others", "--exclude-standard", "--full-name",
                       "--", "."], root) or "").splitlines()
    paths = {item.strip()[len(prefix):] for item in listed if item.strip().startswith(prefix) and item.strip()[len(prefix):]}
    return sorted(path for path in paths if (root / path).is_file())


_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def changed_lines(root: Path, base: str = "auto", runner: Runner = run_tool) -> dict:
    """這個分支(含還沒提交的修改)相對 base 改到的行(第 24 代):{"lines": {路徑: set(行號)}, "new": set(整個是新的檔案), "base", "error"}。
    路徑相對專案資料夾;刪掉的行不算(新的程式裡已經沒有那一行)。"""
    info = branch_changes(root, base, runner)
    if info["error"]:
        return {"lines": {}, "new": set(), "base": info["base"], "error": info["error"]}
    root = Path(root)
    merge_base = (runner([*SAFE_GIT, "merge-base", info["base"], "HEAD"], root) or "").strip()
    prefix = (runner([*SAFE_GIT, "rev-parse", "--show-prefix"], root) or "").strip()
    text = runner([*SAFE_GIT, "-c", "core.quotepath=off", "diff", "-U0", "--no-color", "--no-ext-diff", "--no-textconv",
                   "--no-renames", merge_base, "--", "."], root) or ""
    lines: dict[str, set[int]] = {}
    path = ""
    for row in text.split("\n"):
        if row.startswith("+++ "):
            target = row[4:].strip()
            path = target[2:][len(prefix):] if target.startswith("b/") and target[2:].startswith(prefix) else ""
        elif row.startswith("@@") and path:
            hunk = _HUNK.match(row)
            if hunk:
                start, count = int(hunk.group(1)), int(hunk.group(2) or 1)
                lines.setdefault(path, set()).update(range(start, start + count))
    tracked = set(lines)
    new = {p for p in info["paths"] if p not in tracked}               # 還沒加進 git 的新檔案:整個都算改到
    return {"lines": lines, "new": new, "base": info["base"], "error": ""}


def on_changed_lines(findings: list[dict], changed: dict, slack: int = 0) -> list[dict]:
    """只留下落在改到的行(或整個是新的檔案)的問題。slack:前後幾行內也算(預設 0)。"""
    out = []
    for f in findings:
        path, line = f.get("file_path", ""), int(f.get("line_start") or 0)
        if path in changed["new"] or any(abs(line - n) <= slack for n in changed["lines"].get(path, ())):
            out.append(f)
    return out
