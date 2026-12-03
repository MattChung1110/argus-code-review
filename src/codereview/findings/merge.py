"""同一行、不同工具回報的同一個問題,合成一個(第 38 代 R4-1)。

大型專案實測:Bandit 和自己的規則在同一個檔案、同一行報了同一件事 238 次
(B602 與 TAINT-CMD、B608 與 TAINT-SQL、B105 與 SEC001、B110 與 BLE001),清單裡每個都出現兩次。

只合併 EQUIVALENT 表裡列出的規則組合:同一行上兩條不同的規則,除非表裡寫明它們講的是同一件事,一律不合併
(例如同一行的 B602 與 SEC001 是兩個問題)。

- 主要的規則:表裡的「主規則」(通常是資料流或自己的規則,它帶著資料從哪裡來的證據)。指紋就是它的指紋,
  所以和以前的檢測比對(新增、還沒處理、修好)不受影響。
- 嚴重度取兩者裡較高的;CWE、程式片段缺的從另一個補。
- 另一個規則記在 also_reported:「來源:規則:指紋」,多個用分號隔開。畫面、匯出、修改包都列出兩個規則代號。
- 標記(誤報、接受風險):標在任何一個規則的指紋上都算數(merge 會把另一個指紋上的標記套到合併後的問題)。
"""
from __future__ import annotations

from codereview.models import Finding, Severity

# 主規則 → 和它講同一件事、可以合進來的規則(來源, 規則代號)
EQUIVALENT: dict[str, tuple[tuple[str, str], ...]] = {
    # 外部輸入流到系統指令;Bandit 只看寫法(shell=True、os.system),資料流知道值從哪裡來
    "TAINT-CMD": (("bandit", "B602"), ("bandit", "B604"), ("bandit", "B605")),
    # 外部輸入組進 SQL;Bandit B608 只看到字串組 SQL
    "TAINT-SQL": (("bandit", "B608"),),
    # 寫死的密碼:自己的規則會排除測試檔、看起來不是密碼的值,Bandit 的三條講的是同一件事
    "SEC001": (("bandit", "B105"), ("bandit", "B106"), ("bandit", "B107")),
    # except 吞掉例外:Ruff BLE001(抓太廣的例外)與 Bandit B110/B112(except 裡 pass、continue)指的是同一個 except
    "BLE001": (("bandit", "B110"), ("bandit", "B112")),
}

_PRIMARY_OF: dict[tuple[str, str], str] = {pair: primary for primary, pairs in EQUIVALENT.items() for pair in pairs}
_SEVERITY_RANK = {Severity.CRITICAL: 0, Severity.HIGH: 1, Severity.MEDIUM: 2, Severity.LOW: 3}
SOURCE_NAMES = {"bandit": "Bandit", "ruff": "Ruff", "taint": "Taint", "secrets": "Secrets"}


def parse(value: str | None) -> list[dict]:
    """also_reported 的文字 → [{"source", "rule_id", "fingerprint"}]。"""
    items = []
    for part in (value or "").split(";"):
        part = part.strip()
        if not part:
            continue
        source, _, rest = part.partition(":")
        rule_id, _, fingerprint = rest.rpartition(":")
        if not rule_id:                                   # 沒有指紋的寫法(「來源:規則」)
            rule_id, fingerprint = rest, ""
        items.append({"source": source, "rule_id": rule_id, "fingerprint": fingerprint})
    return items


def rules_of(value: str | None) -> list[str]:
    """也回報了的規則代號(依序、不重複)。"""
    return list(dict.fromkeys(item["rule_id"] for item in parse(value)))


def fingerprints_of(value: str | None) -> list[str]:
    return [item["fingerprint"] for item in parse(value) if item["fingerprint"]]


def sources_of(value: str | None) -> list[str]:
    return list(dict.fromkeys(item["source"] for item in parse(value)))


def label(value: str | None) -> str:
    """給人看的「也回報了」:例如「Bandit B602」;多個用「, 」隔開。工具名稱是專有名詞,不分語言。"""
    return ", ".join(f"{SOURCE_NAMES.get(item['source'], item['source'])} {item['rule_id']}" for item in parse(value))


def rule_text(d: dict) -> str:
    """規則欄的文字:主規則,後面接也回報了的規則,例如「TAINT-CMD + B602」。"""
    also = rules_of(d.get("also_reported"))
    return " + ".join([d["rule_id"], *[r for r in also if r != d["rule_id"]]])


def _entry(f: Finding) -> str:
    return f"{f.source}:{f.rule_id}:{f.fingerprint}"


def merge(findings: list[Finding]) -> tuple[list[Finding], int]:
    """把表裡列出的同一行重複合成一個。回傳 (合併後的問題, 合併掉幾個)。順序照原本的(合進去的那個不再出現)。
    標記用 mark_of 查(任何一個規則的指紋上的標記都算)。"""
    primaries: dict[tuple[str, int, str], Finding] = {}
    for f in findings:
        if f.rule_id in EQUIVALENT:
            primaries.setdefault((f.file_path, f.line_start, f.rule_id), f)
    if not primaries:
        return findings, 0
    absorbed: set[int] = set()
    for f in findings:
        primary_rule = _PRIMARY_OF.get((f.source, f.rule_id))
        if primary_rule is None:
            continue
        primary = primaries.get((f.file_path, f.line_start, primary_rule))
        if primary is None or primary is f:
            continue
        _absorb(primary, f)
        absorbed.add(id(f))
    if not absorbed:
        return findings, 0
    return [f for f in findings if id(f) not in absorbed], len(absorbed)


def _absorb(primary: Finding, other: Finding) -> None:
    entries = [e for e in (primary.also_reported or "").split(";") if e]
    entry = _entry(other)
    if entry not in entries:
        entries.append(entry)
    primary.also_reported = ";".join(entries)
    if _SEVERITY_RANK[other.severity] < _SEVERITY_RANK[primary.severity]:
        primary.severity = other.severity
    primary.cwe = primary.cwe or other.cwe              # 程式片段不補:它是指紋的一部分,主規則的指紋要和以前一樣
    primary.verified = primary.verified or other.verified
    primary.confidence = max(primary.confidence, other.confidence)


def mark_of(f: Finding, marks: dict) -> str:
    """合併後的問題的標記:主規則的指紋有標記就用它,不然看也回報了的規則的指紋。"""
    mark = marks.get(f.fingerprint, {}).get("mark", "")
    if mark:
        return mark
    for fp in fingerprints_of(f.also_reported):
        mark = marks.get(fp, {}).get("mark", "")
        if mark:
            return mark
    return ""
