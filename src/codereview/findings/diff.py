"""與上一次檢測比較:新增 / 還沒處理 / 復發 / 已修好。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from codereview.findings.merge import fingerprints_of
from codereview.models import Finding

SIMILARITY = 0.8


@dataclass
class DiffResult:
    new: list[Finding] = field(default_factory=list)
    persisting: list[Finding] = field(default_factory=list)
    reappeared: list[Finding] = field(default_factory=list)
    fixed: list[dict] = field(default_factory=list)
    # 上次有、這次沒有重新回報,但那段程式沒有改:不能算修好,原樣帶到這一次(狀態是還沒處理)
    carried: list[Finding] = field(default_factory=list)
    # 這次的指紋 → 它接續的上一次的指紋(同一個問題)。用來算「這個問題是第幾次檢測出現的」
    lineage: dict[str, str] = field(default_factory=dict)

    def summary(self) -> dict[str, int]:
        return {"new": len(self.new), "persisting": len(self.persisting) + len(self.carried),
                "reappeared": len(self.reappeared), "fixed": len(self.fixed), "carried": len(self.carried)}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


AI_TITLE_SIMILARITY = 0.45


def _same_issue(finding: Finding, old: dict, source: str | None = None) -> bool:
    """指紋不同但其實是同一個問題。

    一般情況:同檔案、同函式、同類型,而且程式片段有八成相似(檔案改過後行號差一兩行)。
    AI 的問題:AI 每次的用字與引用的行範圍都可能不同,所以同一個檔案、同一類的問題要另外判斷:
      - 標題講的是同一件事(相似度夠高)→ 同一個問題;
      - 標題不像,但上次那段程式原封不動還在 → 同一個問題(程式沒變,只是 AI 換了說法);
      - 標題不像,而且上次那段程式已經改了 → 是新的問題。
        (不這樣分的話,在舊問題附近新寫出來的 bug 會被當成「還沒處理的舊問題」,等於沒有通知。)
    source:這個檔案現在的內容;沒給的時候退回「行範圍重疊就算同一個」。
    """
    if (finding.file_path, finding.source) != (old["file_path"], old["source"]):
        return False
    if finding.source == "ai" and finding.category == old["category"]:
        old_snippet = _normalize(old.get("snippet", ""))
        if SequenceMatcher(None, finding.title, old.get("title", "")).ratio() >= AI_TITLE_SIMILARITY:
            return True
        if source is None:
            if finding.line_start <= old.get("line_end", old["line_start"]) + 2 \
                    and old["line_start"] <= finding.line_end + 2:
                return True
        elif old_snippet and old_snippet in _normalize(source):
            new_snippet = _normalize(finding.snippet)
            if new_snippet and (new_snippet in old_snippet or old_snippet in new_snippet
                                or SequenceMatcher(None, new_snippet, old_snippet).ratio() >= 0.5):
                return True
        return False
    if (finding.rule_id, finding.symbol, finding.category) != (old["rule_id"], old.get("symbol", ""), old["category"]):
        return False
    a, b = _normalize(finding.snippet), _normalize(old.get("snippet", ""))
    return bool(a and b) and SequenceMatcher(None, a, b).ratio() >= SIMILARITY


def still_there(old: dict, sources: dict[str, str], unchanged: set[str]) -> bool:
    """上次那個問題指到的程式,現在是不是還原封不動在那裡。"""
    path = old["file_path"]
    if path not in sources:
        return False                                   # 檔案不見了
    if path in unchanged:
        return True                                    # 整個檔案和上次一模一樣
    snippet = _normalize(old.get("snippet", ""))
    if not snippet:
        # 沒有留下程式片段(循環依賴、整個檔案的規則):看不出那段程式還在不在。
        # 不能因為檔案改過就算修好;回答「還在」,讓後面依「這次那個工具有沒有執行、AI 有沒有重新審查」來判斷
        return True
    return snippet in _normalize(sources[path])


def compare(current: list[Finding], previous: list[dict], historic: set[str], *,
            sources: dict[str, str] | None = None, unchanged: set[str] | None = None,
            not_run: set[str] | None = None, ai_reviewed: set[str] | None = None,
            keep=None) -> DiffResult:
    """previous:上一次的問題(dict);historic:更早之前出現過的指紋。

    「已修好」的認定(要有 sources 才會做;沒給時維持舊的行為,只看指紋):
      上次有、這次沒有的問題,只有在下面的情況才算修好:
        1. 檔案不見了,或那段程式已經不在檔案裡(程式真的改了);
        2. 程式沒改,但這次同一個檢查工具有執行、而且它的結果是固定的(規則引擎),卻不再回報
           (例如修了別的檔案讓循環依賴或型別錯誤消失)。
      其他情況一律不算修好,原樣帶到這一次:
        - 程式沒改,而這個問題是 AI 找到的(AI 每次的說法不一定一樣,沒有重新講到不代表修好);
        - 程式沒改,而這次那個檢查工具沒有執行(例如這次用快速檢測,或工具沒安裝)。
    sources:這次每個檔案的內容;unchanged:內容雜湊和上次相同的檔案;
    not_run:這次沒有執行的問題來源(finding.source);ai_reviewed:這次 AI 真的重新審查過的檔案。
    keep(舊問題的 dict) 回傳 True 的:這次沒有檢查到它(按模組檢測時範圍外的檔案),一律原樣沿用。
    """
    previous_by_fp = {d["fingerprint"]: d for d in previous}
    result = DiffResult()
    matched: set[str] = set()
    unmatched: list[Finding] = []
    for f in current:
        fp = f.fingerprint
        if fp in previous_by_fp:
            matched.add(fp)
            result.lineage[fp] = fp
            f.status = "persisting"
            result.persisting.append(f)
        else:
            unmatched.append(f)

    # 同一行兩個工具的重複合成一個之後(findings/merge.py):併進來的那個規則上次是單獨一筆,它不是修好了,
    # 是併進這次的問題;反過來,上次合併過的問題這次只剩另一個工具回報,也是同一個問題
    merged_into = {fp: f.fingerprint for f in current for fp in fingerprints_of(f.also_reported)}
    leftovers = {fp: d for fp, d in previous_by_fp.items() if fp not in matched and fp not in merged_into}
    was_merged = {fp: old_fp for old_fp, d in leftovers.items() for fp in fingerprints_of(d.get("also_reported"))}
    for f in unmatched:
        twin = _twin(f, leftovers, was_merged, sources)
        if twin is not None:
            del leftovers[twin]
            result.lineage[f.fingerprint] = twin
            f.status = "persisting"
            result.persisting.append(f)
        elif f.fingerprint in historic:
            f.status = "reappeared"
            result.reappeared.append(f)
        else:
            f.status = "new"
            result.new.append(f)
    if sources is None:
        result.fixed = list(leftovers.values())
        return result

    unchanged, not_run, ai_reviewed = unchanged or set(), not_run or set(), ai_reviewed or set()
    for old in leftovers.values():
        if _really_fixed(old, sources, unchanged, not_run, ai_reviewed, keep):
            result.fixed.append(old)
        else:
            result.carried.append(_carry(old))
            result.lineage[old["fingerprint"]] = old["fingerprint"]
    return result


def _twin(f: Finding, leftovers: dict[str, dict], was_merged: dict[str, str], sources: dict[str, str] | None) -> str | None:
    """這次指紋對不上的問題,上一次是哪一個(指紋);認不出來就是 None。
    先看上次合併過的問題(它這次只剩另一個工具回報),再看是不是同一個問題換了寫法。"""
    twin = was_merged.get(f.fingerprint)
    if twin in leftovers:
        return twin
    source = sources.get(f.file_path) if sources is not None else None
    return next((fp for fp, d in leftovers.items() if _same_issue(f, d, source)), None)


def _really_fixed(old: dict, sources: dict[str, str], unchanged: set[str], not_run: set[str], ai_reviewed: set[str],
                  keep) -> bool:
    """上次有、這次沒有的問題,算不算修好(不算的就原樣沿用到這一次)。"""
    if keep is not None and keep(old):
        return False                    # 這次沒有檢查到它(不在範圍內,或那項檢查這次不跑)
    if not still_there(old, sources, unchanged):
        return True                     # 程式真的改了(或檔案不見了)
    if old["source"] == "ai":
        # 檔案改過、AI 這次重新審查過、而且不再提這個問題:採信 AI,算修好。檔案沒改:AI 只是這次沒講到
        return old["file_path"] not in unchanged and old["file_path"] in ai_reviewed and old.get("verified", True)
    return old["source"] not in not_run  # 固定結果的工具這次有執行而且不再回報才算;沒執行不能說修好


def _carry(old: dict) -> Finding:
    finding = Finding.from_dict(old)
    finding.status = "persisting"
    return finding
