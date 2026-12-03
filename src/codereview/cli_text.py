"""命令列終端輸出的語言(第 38 代):`codereview scan --lang en` 時,進度、結果摘要、範圍與基準的說明都是英文;
简体中文把句型轉成简体。繁體中文(預設)一個字都不變。

句型裡的 {} 是值:路徑、檔名、數字、分支名稱照原樣(使用者的資料),品質門檻、問題標題用和 HTML 報告同一套翻譯。
"""
from __future__ import annotations

import re

EN: dict[str, str] = {
    "[進行中] {}": "[running] {0}",
    "健康分數:{}": "Health score: {0}",
    "問題數:{}": "Findings: {0}",
    "品質門檻:{}({})": "Quality gate: {0} ({1})",
    "與上次比較:新增 {}、還沒處理 {}、復發 {}、已修好 {}":
        "Compared with the previous scan: {0} new, {1} still open, {2} reappeared, {3} fixed",
    "原始碼未被修改:{}": "Source left unchanged: {0}",
    "AI 用量:約 US${}": "AI usage: about US${0}",
    "報告:{}": "Report: {0}",
    "[範圍] {}這次檢查整個專案。": "[scope] {0} Checking the whole project this time.",
    "[範圍] 和 {} 比,沒有改過或新加的程式檔,不用檢測。":
        "[scope] No code files changed or added compared with {0}; nothing to scan.",
    "[範圍] 這個分支相對 {}(分岔點 {})改了 {} 個程式檔,只檢查這些。":
        "[scope] This branch changed {2} code files compared with {0} (merge base {1}); checking only those.",
    "[範圍] 這個專案還沒檢測過,這次檢查整個專案;之後就能只檢查異動。":
        "[scope] This project has not been scanned before, so the whole project is checked this time; "
        "later scans can check only the changes.",
    "[範圍] 和上一次檢測比,沒有改過或新加的程式檔,不用檢測。":
        "[scope] No code files changed or added since the previous scan; nothing to scan.",
    "[範圍] 只檢查異動:改過 {} 個、新增 {} 個、刪除 {} 個,加上匯入了它們的 {} 個,共檢查 {} 個檔案。":
        "[scope] Checking only the changes: {0} changed, {1} added, {2} deleted, plus {3} files that import them; "
        "{4} files checked in all.",
    "[基準] 記下 {} 個還沒處理的問題:{}": "[baseline] Recorded {0} open findings: {1}",
    "[基準] 基準之外新出現 {} 個問題(其中嚴重、高風險 {} 個);基準裡原本的不算。":
        "[baseline] {0} new findings outside the baseline ({1} of them critical or high); findings already in the "
        "baseline do not count.",
    "[改到的行] {}這次照全部的問題算。": "[changed lines] {0} Counting all findings this time.",
    "[改到的行] 相對 {} 改到 {} 行、新增 {} 個檔案;落在改到的行上的問題 {} 個(全部 {} 個)。":
        "[changed lines] {1} lines changed and {2} files added compared with {0}; {3} findings are on changed lines "
        "({4} in all).",
    # gitinfo 的說明(放在上面的 {} 裡)
    "這個資料夾不是 git 儲存庫,沒有分支可以比。": "This folder is not a git repository, so there is no branch to compare.",
    "看不懂要比較的分支名稱:{}": "Cannot read the branch name to compare: {0}",
    "找不到要比較的分支({})。": "Cannot find the branch to compare ({0}).",
}

# 檢測的步驟(scan.STAGES;AI 審查另外帶著第幾個檔案)
STAGES_EN: dict[str, str] = {
    "探索檔案": "Discovering files", "解析程式": "Parsing code", "建立架構圖": "Building the architecture map",
    "規則引擎檢測": "Running the rule engine", "資料流與資料庫分析": "Analysing data flow and the database",
    "AI 審查": "AI review", "比較差異": "Comparing with the previous scan", "儲存結果": "Saving results",
}
_AI_STEP = re.compile(r"AI 審查 (\d+)/(\d+):(.*)", re.S)


def _patterns() -> list[tuple[re.Pattern, str]]:
    return [(re.compile("".join("(.*?)" if part == "{}" else re.escape(part)
                                for part in re.split(r"(\{\})", key)) + r"\Z", re.S), english)
            for key, english in EN.items()]


def line(language: str, template: str, *values) -> str:
    """終端的一行:template 是繁體中文的句型(EN 的鍵),values 是放進去的值。"""
    english = EN.get(template) if language == "en" else None
    if english is not None:
        from codereview.desktop.sentences import singular_en

        return singular_en(english.format(*values))
    if language == "zh_CN":
        from codereview.reports.export_labels import Localizer

        return Localizer("zh_CN").label(template).format(*values)
    return template.format(*values)


def stage(language: str, text: str) -> str:
    """進度的步驟名稱(AI 審查的那一步後面是檔案路徑,路徑照原樣)。"""
    if language not in ("en", "zh_CN"):
        return text
    step = _AI_STEP.fullmatch(text)
    if language == "en":
        return f"AI review {step.group(1)}/{step.group(2)}: {step.group(3)}" if step else STAGES_EN.get(text, text)
    from codereview.reports.export_labels import Localizer

    convert = Localizer("zh_CN").label
    return f"{convert('AI 審查')} {step.group(1)}/{step.group(2)}:{step.group(3)}" if step else convert(text)


def message(language: str, text: str) -> str:
    """一整句組好的說明(gitinfo 的錯誤):比對 EN 的句型,值照原樣;比對不到照原文。"""
    if language == "zh_CN":
        from codereview.reports.export_labels import Localizer

        return Localizer("zh_CN").label(text)
    if language != "en" or not text:
        return text
    for pattern, english in _patterns():
        match = pattern.fullmatch(text)
        if match:
            return english.format(*match.groups())
    return text
