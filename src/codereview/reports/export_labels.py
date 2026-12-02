"""匯出(Excel、CSV)跟著介面語言:固定的標籤查表,問題的標題與說明用畫面同一套翻譯。

繁體中文時每個字都和原本一樣(Localizer 什麼都不換);English 查 EN 表、問題用 titles_en 與 paragraphs_en;
简体中文整句轉換。查不到的照原文,不會變成空白。
"""
from __future__ import annotations

EN: dict[str, str] = {
    # 審查意見的標籤(第 3 代起也在報表裡)
    "審查意見": "Review label", "必須修": "Must fix", "應該修": "Should fix", "小地方": "Nit", "做得好": "Good",
    "可以考慮": "Optional", "參考": "FYI",
    # 工作表與摘要
    "摘要": "Summary", "問題清單": "Findings", "專案": "Project", "檢測編號": "Scan", "完成時間": "Finished",
    "檢測方式": "Mode", "健康分數": "Health score", "品質門檻": "Quality gate", "門檻原因": "Gate reasons",
    "嚴重問題": "Critical findings", "高問題": "High findings", "中問題": "Medium findings", "低問題": "Low findings",
    "檔案數": "Files", "程式行數": "Lines of code", "原始碼未被修改": "Source left unchanged", "是": "Yes", "否": "No",
    "建議優先處理": "Priorities",
    # 欄位
    "嚴重度": "Severity", "規則": "Rule", "問題": "Finding", "檔案": "File", "行號": "Line", "所屬函式": "Function",
    "類型": "Category", "來源": "Source", "狀態": "Status", "標記": "Mark", "說明": "Description", "風險": "Risk",
    "修正建議": "Suggestion", "CWE": "CWE",
    "負責人": "Owner", "放了幾天": "Days open", "修改包第幾批": "Fix pack batch",
    # 值
    "嚴重": "Critical", "高": "High", "中": "Medium", "低": "Low",
    "新增": "New", "還沒處理": "Still open", "復發": "Reappeared",
    "誤報": "False positive", "接受風險": "Accepted risk", "不值得修改": "Not worth fixing",
    "已標記誤報": "Marked as false positive", "已接受風險": "Risk accepted", "不值得修改,已結案": "Not worth fixing, closed",
    "通過": "Pass", "警告": "Warning", "失敗": "Fail",
    # 健康評級(findings/scoring.GRADES 的 title)
    "狀況良好": "In good shape", "大致良好": "Mostly good", "需要留意": "Needs attention", "風險偏高": "High risk",
    "需要立刻處理": "Needs action now",
}


# 工具的中文名稱(analyzers/external.TOOL_LABELS,與檢測時補上的)
TOOL_EN: dict[str, str] = {
    "複雜度分析": "Complexity analysis", "密碼外洩掃描": "Secret scanning", "資料流污點分析": "Taint analysis",
    "資料庫結構檢查": "Database schema checks", "pip-audit(套件漏洞)": "pip-audit (package vulnerabilities)",
    "git 變更紀錄": "git history", "專案自己的測試": "Project's own tests", "行為基準比對": "Behaviour baseline",
    "邏輯檢查": "Logic checks", "結構檢查": "Structure checks", "套件宣告比對": "Package declarations",
    "函式與檔案長度": "Function and file length", "套件版本檢查": "Package version pinning",
    "JS/TS 基本檢查": "JS/TS basics", "危險寫法規則": "Dangerous pattern rules", "設定檔檢查": "Config file checks",
    "程式碼衛生": "Code hygiene", "AI 審查": "AI review",
}


def english_of(labels: dict[str, str]) -> dict[str, str]:
    """{代碼: 中文標籤} 換成 {代碼: 英文}(英文只寫在 EN 一個地方,其他地方由它算出來,不會各寫一份而不一致)。"""
    return {key: EN.get(label, label) for key, label in labels.items()}


class Localizer:
    """依語言換字。language 是 zh_TW(預設,什麼都不換)、zh_CN 或 en。"""

    def __init__(self, language: str = "zh_TW"):
        self.language = language if language in ("en", "zh_CN") else "zh_TW"
        self._convert = None
        if self.language == "zh_CN":
            from codereview.desktop.sentences import _simplified

            self._convert = _simplified()

    def label(self, text: str) -> str:
        """固定的標籤(欄位名稱、嚴重度、狀態……)。"""
        if self.language == "en":
            return EN.get(text, text)
        return self._convert(text) if self._convert and text else text

    def title(self, text: str) -> str:
        """問題的標題。"""
        if self.language == "zh_TW" or not text:
            return text
        from codereview.desktop.sentences import finding_title

        return finding_title(text, self.language)

    def text(self, text: str) -> str:
        """問題的說明、風險、建議、門檻原因(可能好幾段)。"""
        if self.language == "zh_TW" or not text:
            return text
        from codereview.desktop.sentences import finding_text

        return finding_text(text, self.language)

    def summary(self, summary: dict) -> dict:
        """主管摘要:AI 寫的照原樣(已經是檢測當時的語言),固定句型跟著語言。"""
        if self.language == "zh_TW" or summary.get("by_ai"):
            return summary
        from codereview.desktop.sentences import by_sentence, priority_line

        return {**summary, "summary": by_sentence(summary.get("summary", ""), self.language),
                "priorities": [priority_line(p, self.language) for p in summary.get("priorities", [])]}
