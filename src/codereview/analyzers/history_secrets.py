"""git 歷史裡已經刪掉的金鑰(第 18 代的突變,第 25 代轉正)。

金鑰從程式碼刪掉之後,還留在 git 的歷史裡:任何拿到這個儲存庫的人,用 git log -p 就看得到。
原本只檢查「現在的檔案」,所以刪掉的金鑰從來不會被報出來。這裡讀最近的提交加進來的行,
用同一套金鑰規則找;現在的檔案裡已經沒有那一行的,報成 SEC-HIST001。

  - 只執行唯讀的 git log,關掉專案自己設定的外部程式(見 gitinfo.SAFE_GIT)
  - 最多看最近 HISTORY_COMMITS 個提交、git 最多跑 HISTORY_SECONDS 秒
  - 報出來的內容一律遮罩
  - 畫面:全專案檢測時預設會找,專案設定頁可以關;命令列:--history-secrets
"""
from __future__ import annotations

import re
from pathlib import Path

from codereview.analyzers.base import Runner, run_tool
from codereview.analyzers.secrets import secret_findings
from codereview.gitinfo import SAFE_GIT
from codereview.models import Finding, Severity

HISTORY_COMMITS = 500
HISTORY_SECONDS = 60
MAX_LINE = 2000
CACHE_SIZE = 4
# 第 25 代第 9 輪:轉正之後每次全專案檢測都會做。git log -p 讀 500 個提交在大的儲存庫要好幾秒,
# 歷史沒變(HEAD 一樣)時結果一樣:記住 {(專案, HEAD): 歷史裡找到的候選},只重新比對「現在的檔案裡還有沒有」
_CACHE: dict[tuple[str, str], list[tuple]] = {}
_COMMIT = re.compile(r"^\x1e([0-9a-f]{7,64})\x1f([^\x1f]*)\x1f([^\x1f]*)$")


def _log(root: Path, runner: Runner) -> str:
    return runner([*SAFE_GIT, "-c", "core.quotepath=off", "log", "-p", "--no-merges", "--no-color", "--no-ext-diff",
                   "--no-textconv", "--unified=0", "--diff-filter=AM", f"-n{HISTORY_COMMITS}", "--date=short",
                   "--format=%x1e%h%x1f%ad%x1f%an", "--", "."], root) or ""


def _added_lines(text: str):
    """一行一行讀 git log -p 的輸出,產生 (提交, 日期, 作者, 檔案, 加進來的那一行)。"""
    commit = date = author = path = ""
    for line in text.split("\n"):           # 不能用 splitlines():它把 \x1e、\x1f 也當成換行
        line = line.rstrip("\r")
        head = _COMMIT.match(line)
        if head:
            commit, date, author = head.groups()
            path = ""
        elif line.startswith("+++ "):
            target = line[4:].strip()
            path = target[2:] if target.startswith("b/") else ""
        elif line.startswith("+") and path and commit and len(line) <= MAX_LINE:
            yield commit, date, author, path, line[1:]


def _candidates(root: Path, runner: Runner, cache: bool) -> list[tuple]:
    """歷史裡加進來、看起來像金鑰的行:[(提交, 日期, 作者, 相對路徑, 那一行, 標題, 遮罩後的片段)]。"""
    head = (runner([*SAFE_GIT, "rev-parse", "HEAD"], root) or "").strip() if cache else ""
    key = (str(root.resolve()), head)
    if head and key in _CACHE:
        return _CACHE[key]
    prefix = (runner([*SAFE_GIT, "rev-parse", "--show-prefix"], root) or "").strip()
    found = []
    for commit, date, author, path, line in _added_lines(_log(root, runner)):
        hits = secret_findings(path, line)
        if hits:
            relative = path[len(prefix):] if prefix and path.startswith(prefix) else path
            found.append((commit, date, author, relative, line, hits[0].title, hits[0].snippet))
    if head:
        while len(_CACHE) >= CACHE_SIZE:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = found
    return found


def history_findings(root: Path | str, runner: Runner | None = None) -> list[Finding]:
    """最近的提交加進來、現在的檔案裡已經沒有的金鑰。不是 git 儲存庫或沒有 git 時回傳空的。
    沒有指定 runner(真的執行 git)時,同一個 HEAD 的歷史只讀一次。"""
    root = Path(root)
    cache = runner is None
    runner = runner or (lambda cmd, cwd: run_tool(cmd, cwd, timeout=HISTORY_SECONDS))
    current: dict[str, str] = {}
    out: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for commit, date, author, relative, line, title, snippet in _candidates(root, runner, cache):
        if relative not in current:
            try:
                current[relative] = (root / relative).read_text(encoding="utf-8", errors="replace")
            except OSError:
                current[relative] = ""
        if line.strip() and line.strip() in current[relative]:
            continue                                  # 還在現在的檔案裡:一般的金鑰檢查會報,這裡不重複
        if (relative, snippet) in seen:
            continue
        seen.add((relative, snippet))
        out.append(Finding(
            rule_id="SEC-HIST001", source="secrets", category="security", severity=Severity.HIGH,
            title="刪掉的金鑰還留在 git 歷史裡",
            message=f"{title}在提交 {commit}({date},{author[:40]})加進 {relative};現在的檔案裡已經沒有,"
                    "但任何拿到這個儲存庫的人都能從歷史裡讀到(內容已遮罩)。",
            risk="刪掉程式碼不會把金鑰從 git 歷史裡移除;儲存庫被複製、外流或公開時,這把金鑰等於外洩。",
            suggestion="先到發金鑰的服務撤銷並換一把新的(這一步最重要);需要時再用 git filter-repo 之類的工具改寫歷史。",
            cwe="CWE-798", file_path=relative, line_start=1, line_end=1, snippet=snippet))
    return out
