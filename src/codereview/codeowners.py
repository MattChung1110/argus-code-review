"""專案自己寫的負責人檔案(CODEOWNERS):每個檔案由誰負責(第 7 代)。

GitHub 與 GitLab 都讀這個檔案:放在 .github/、專案根目錄或 docs/ 底下。每一行是「路徑樣式 負責人…」,
後面的規則蓋過前面的(最後一個比對到的為準);負責人可以是 @帳號、@組織/團隊或電子郵件。
樣式的寫法和 .gitignore 一樣:開頭的 / 表示從根目錄算、結尾的 / 表示資料夾、* 不跨資料夾、** 可以跨。
只讀檔案,不連網。
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PLACES = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS", ".gitlab/CODEOWNERS")
MAX_BYTES = 512 * 1024
MAX_RULES = 3000                           # 規則再多就只看最後的 3000 條(最後比對到的為準,後面的比較重要)


def find(root: Path | str) -> Path | None:
    """第一個存在的負責人檔案(依 GitHub 找的順序)。"""
    for place in PLACES:
        path = Path(root) / place
        if path.is_file():
            return path
    return None


@lru_cache(maxsize=4096)                  # 第 13 代:規則多於快取時,每個檔案都要重新編譯一次全部的樣式
def _pattern(pattern: str) -> re.Pattern:
    """把一個 CODEOWNERS 樣式換成正規表示式(比對用 / 分隔的相對路徑)。"""
    anchored = pattern.startswith("/") or "/" in pattern.rstrip("/")
    folder = pattern.endswith("/")
    body = pattern.strip("/")
    out = []
    i = 0
    while i < len(body):
        if body.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif body.startswith("**", i):
            out.append(".*")
            i += 2
        elif body[i] == "*":
            out.append("[^/]*")
            i += 1
        elif body[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(body[i]))
            i += 1
    core = "".join(out)
    head = "^" if anchored else "^(?:.*/)?"
    if folder:
        tail = "/.*$"
    elif body.endswith("*") and not body.endswith("**"):
        tail = "$"                                        # 「docs/*」只到 docs 這一層,不含更深的資料夾
    else:
        tail = "(?:/.*)?$"                                # 其他樣式也比對到同名資料夾底下的檔案
    return re.compile(head + core + tail)


def parse(text: str) -> list[tuple[str, list[str]]]:
    """[(樣式, [負責人…])];註解、空行、GitLab 的 [段落] 標題略過。沒有寫負責人的規則表示「沒有人負責」。"""
    rules = []
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith(("#", "[", "^[", "!")):          # 「!」排除的寫法 GitHub 不支援(第 12 代):整行略過
            continue
        parts = re.split(r"(?<!\\)\s+", line.strip())          # 反斜線跳脫的空白(docs/My\ File.md)不切開
        rules.append((parts[0].replace("\\ ", " "), [p for p in parts[1:] if p.startswith("@") or "@" in p]))
    return rules


def owners_of(rules: list[tuple[str, list[str]]], path: str) -> list[str]:
    """這個檔案的負責人(最後一個比對到的規則)。"""
    path = path.replace("\\", "/").lstrip("/")
    for pattern, owners in reversed(rules):
        if _pattern(pattern).match(path):
            return owners
    return []


def owners_for(root: Path | str, paths) -> dict[str, str]:
    """{路徑: "負責人 負責人"};沒有負責人檔案、或檔案太大讀不了時是空的。"""
    source = find(root)
    if source is None:
        return {}
    try:
        if source.stat().st_size > MAX_BYTES:
            return {}
        rules = parse(source.read_text(encoding="utf-8", errors="replace"))[-MAX_RULES:]
    except OSError:
        return {}
    out = {}
    for path in set(paths):
        owners = owners_of(rules, path)
        if owners:
            out[path] = " ".join(owners)
    return out
