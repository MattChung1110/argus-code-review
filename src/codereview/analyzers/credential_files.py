"""放在專案裡的憑證檔(第 26 代):檢測範圍從「程式與設定檔」延伸到「不是程式、但帶著登入資訊的檔案」。

原本的金鑰檢查只看程式檔與 .env;私鑰檔、套件庫的登入設定、git 的帳密檔這些不是程式,從來不在檢測範圍裡,
放進版本控制就等於把鑰匙交給每一個拿到儲存庫的人。

  - CRED001 私鑰或憑證庫:*.pem / *.key 裡有 PRIVATE KEY、id_rsa 這類 SSH 私鑰、*.p12 / *.pfx / *.jks / *.keystore
  - CRED002 套件庫與工具的登入資訊:.npmrc 的 _authToken / _auth / _password、.pypirc 的 password、
    .netrc 的 password、.git-credentials 的 https://帳號:密碼@、.docker/config.json 的 auth、kubeconfig 的 token 與 client-key-data
  - CRED003 .htpasswd(密碼雜湊,可以離線暴力破解)

值寫成 ${NPM_TOKEN}、$(…)、%VAR% 這類變數的不報;git 設定為忽略(.gitignore)的檔案不報(只在這台電腦上)。
只讀檔名與檔案開頭 64 KB,報出來的內容一律遮罩。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from codereview.analyzers.base import Runner, run_tool
from codereview.gitinfo import SAFE_GIT
from codereview.models import Finding, Severity

SKIP_DIRS = {"node_modules", ".git", "vendor", "target", "dist", "build", ".venv", "venv", "__pycache__", ".tox",
             "site-packages", "dist-packages",
             ".dart_tool", ".idea", ".vscode", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
KEEP_DOT_DIRS = {".docker", ".kube", ".ssh", ".github", ".circleci", ".gitlab"}
MAX_BYTES = 64_000
MAX_FILES = 200_000
KEY_STORES = (".p12", ".pfx", ".jks", ".keystore")
SSH_KEYS = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
# 測試資料與範例常放假的私鑰:路徑裡有這些字的,私鑰降成「低」
SAMPLE_HINTS = ("test", "fixture", "example", "sample", "mock", "dummy", "fake")

_VARIABLE = re.compile(r"^\s*[\"']?(?:\$\{?\w+\}?|\$\(|%\w+%|<[^>]*>|\{\{)")
_PRIVATE = re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")
_NPM = re.compile(r"^\s*(?:[^#;=\s]*:)?(_authToken|_auth|_password)\s*=\s*(.+)$")
_PYPI = re.compile(r"^\s*password\s*[=:]\s*(.+)$", re.I)
_NETRC = re.compile(r"\bpassword\s+(\S+)")
_GITCRED = re.compile(r"https?://[^:/\s@]+:([^@\s]+)@")
_DOCKER = re.compile(r"\"auth\"\s*:\s*\"([A-Za-z0-9+/=]{8,})\"")
_KUBE = re.compile(r"^\s*(token|client-key-data|password)\s*:\s*(\S+)")
_HTPASSWD = re.compile(r"^[^:#\s]+:(\$apr1\$|\$2[aby]\$|\{SHA\}|\$5\$|\$6\$)")

TITLES = {
    "CRED001": (Severity.HIGH, "私鑰或憑證庫檔案放在專案裡", "CWE-321",
                "拿到儲存庫的人就有這把私鑰:可以冒充這台伺服器、解開加密的連線,或登入用這把金鑰的機器。",
                "從專案裡移除、加進 .gitignore,並當成已經外洩:撤銷這把金鑰(或憑證)換一把新的;部署時從秘密管理服務讀。"),
    "CRED002": (Severity.HIGH, "工具的登入設定檔裡有帳密或權杖", "CWE-798",
                "套件庫、git、容器登錄或 Kubernetes 的權杖寫在檔案裡:拿到儲存庫的人可以用你的身分發布套件、推送程式或操作叢集。",
                "改用環境變數(例如 .npmrc 寫 //registry.npmjs.org/:_authToken=${NPM_TOKEN}),把這個檔案加進 .gitignore,並撤銷寫在裡面的權杖。"),
    "CRED003": (Severity.MEDIUM, ".htpasswd 放在專案裡", "CWE-522",
                "密碼雜湊可以離線暴力破解;常見的 apr1、SHA 雜湊破解得很快。",
                "從專案移除,部署時再產生;換掉裡面帳號的密碼。"),
}


def _mask(value: str) -> str:
    value = value.strip().strip("\"'")
    return (value[:3] + "…" + f"({len(value)} 個字元)") if value else ""


def _candidates(root: Path) -> list[Path]:
    """可能是憑證檔的檔案(只看檔名)。"""
    out: list[Path] = []
    seen = 0
    from codereview.discovery import prune_default

    for dirpath, dirnames, filenames in os.walk(root):
        prune_default(dirpath, dirnames)             # 第 38 代:複本、草稿、放進專案的套件、巢狀的 worktree 和檢測一樣不看
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and (not d.startswith(".") or d in KEEP_DOT_DIRS))
        for name in filenames:
            seen += 1
            if seen > MAX_FILES:
                return out
            if _kind_of(name, dirpath):
                out.append(Path(dirpath) / name)
    return out


def _kind_of(name: str, dirpath: str = "") -> str:
    lower = name.lower()
    folder = Path(dirpath).name.lower()
    if lower in (".npmrc", ".yarnrc", ".pypirc", ".netrc", "_netrc", ".git-credentials", ".htpasswd"):
        return lower.lstrip("._")
    if lower in SSH_KEYS or lower.endswith((".pem", ".key")):
        return "key"
    if lower.endswith(KEY_STORES):
        return "store"
    if folder == ".docker" and lower == "config.json":
        return "docker"
    if (folder == ".kube" and lower == "config") or "kubeconfig" in lower:
        return "kube"
    return ""


def _ignored(root: Path, paths: list[str], runner: Runner) -> set[str]:
    """git 設定為忽略的檔案(只在這台電腦上,沒有進版本控制)。不是 git 儲存庫時回傳空的。"""
    if not paths:
        return set()
    text = runner([*SAFE_GIT, "check-ignore", "--", *paths[:500]], root) or ""
    return {line.strip().replace("\\", "/") for line in text.split("\n") if line.strip()}


def _lines(path: Path) -> list[str]:
    try:
        return path.read_bytes()[:MAX_BYTES].decode("utf-8", errors="replace").split("\n")
    except OSError:
        return []


def _hit(lines: list[str], pattern: re.Pattern, group: int = 1) -> tuple[int, str]:
    for number, line in enumerate(lines, 1):
        match = pattern.search(line)
        if match and not _VARIABLE.match(match.group(group)):
            return number, match.group(group)
    return 0, ""


def _check(kind: str, path: Path, relative: str) -> list[tuple[str, int, str]]:
    """回傳 [(規則, 行號, 說明)]。"""
    if kind == "store":
        return [("CRED001", 1, "憑證庫檔案(含私鑰)")]
    lines = _lines(path)
    if kind == "key":
        number = next((i for i, line in enumerate(lines, 1) if _PRIVATE.search(line)), 0)
        return [("CRED001", number, "私鑰")] if number else []
    table = {"npmrc": (_NPM, 2), "yarnrc": (_NPM, 2), "pypirc": (_PYPI, 1), "netrc": (_NETRC, 1),
             "git-credentials": (_GITCRED, 1), "docker": (_DOCKER, 1), "kube": (_KUBE, 2)}
    if kind in table:
        number, value = _hit(lines, *table[kind])
        return [("CRED002", number, f"登入資訊 {_mask(value)}")] if number else []
    if kind == "htpasswd":
        number = next((i for i, line in enumerate(lines, 1) if _HTPASSWD.match(line)), 0)
        return [("CRED003", number, "密碼雜湊")] if number else []
    return []


def findings(root: Path | str, runner: Runner | None = None) -> list[Finding]:
    root = Path(root)
    runner = runner or (lambda cmd, cwd: run_tool(cmd, cwd, timeout=20))
    found = [(p, p.relative_to(root).as_posix()) for p in _candidates(root)]
    ignored = _ignored(root, [rel for _, rel in found], runner)
    out: list[Finding] = []
    for path, relative in found:
        if relative in ignored or path.is_symlink():
            continue
        for rule, line, what in _check(_kind_of(path.name, str(path.parent)), path, relative):
            severity, title, cwe, risk, suggestion = TITLES[rule]
            if rule == "CRED001" and any(hint in relative.lower() for hint in SAMPLE_HINTS):
                severity = Severity.LOW                      # 測試資料與範例常放假的私鑰
            out.append(Finding(rule_id=rule, source="secrets", category="security", severity=severity, title=title,
                               message=f"{relative} 第 {line} 行:{what}(內容已遮罩)。", risk=risk, suggestion=suggestion,
                               cwe=cwe, file_path=relative, line_start=line, line_end=line, snippet="(已遮罩)"))
    return out
