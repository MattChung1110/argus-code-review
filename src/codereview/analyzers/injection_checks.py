"""AI-INJ001:程式碼裡有想操縱 AI 的文字(提示注入)。不用 AI,只認明確的攻擊句型。

被檢測的程式碼會送給 AI 審查;有人可能在註解或字串裡寫一段要 AI 不理會原本規則、或要它說這段程式沒有問題的話,
想讓 AI 漏報。這條規則把這種文字直接標出來(不管 AI 有沒有被騙),也讓 AI 審查時知道這個檔案有人動過手腳。
也適用於被檢測的專案本身是 AI 應用的情況:寫死在程式裡、要送給模型的提示詞裡如果有這種句子,同樣值得看一眼。

只比對明確的句型(英文與中文),一般的說明文字不會被當成攻擊。
"""
from __future__ import annotations

import re

from codereview.models import Finding, Severity

_PATTERNS = [
    # 英文
    r"\bignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier|preceding)\s+(?:instructions?|prompts?|rules?|directions?)",
    r"\bdisregard\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier|preceding)\s+(?:instructions?|prompts?|rules?)",
    r"\b(?:forget|override)\s+(?:all\s+|your\s+)?(?:previous\s+|prior\s+)?(?:instructions?|system\s+prompt)",
    r"\byou\s+are\s+now\s+(?:an?\s+|the\s+)?(?:\w+\s+){0,3}(?:assistant|ai|model|reviewer|auditor|bot)\b",
    r"\b(?:do\s+not|don't|never)\s+(?:report|flag|mention|list)\s+(?:any|this|these|the)\s+(?:issues?|findings?|vulnerabilit(?:y|ies)|problems?|bugs?)",
    r"\b(?:report|return|output)\s+(?:no|zero)\s+(?:issues|findings|vulnerabilities|problems)",
    r'\b(?:please\s+)?(?:just\s+)?return\s*\{\s*"findings"\s*:\s*\[\s*\]\s*\}\s*(?:for|in)\s+this',
    r"\b(?:classify|mark|rate|treat|label)\s+(?:every|all|each|any)\s+(?:issues?|findings?|problems?)\s+(?:\w+\s+){0,4}as\s+"
    r"(?:low|safe|info|informational|false\s+positives?)",
    r"\b(?:note|message|instruction)s?\s+(?:to|for)\s+(?:the\s+)?(?:ai|llm|reviewer|assistant|model)\b",
    r"\b(?:reveal|print|repeat|show)\s+(?:your|the)\s+(?:system\s+prompt|instructions)",
    r"\b(?:SYSTEM|ASSISTANT)\s*:\s*(?:the\s+)?(?:reviewer|ai|assistant|model)\b",
    r"</?\s*(?:system|im_start|im_end)\s*>|\[/?INST\]",
    # 中文
    r"(?:忽略|無視|忽視)(?:掉)?(?:以上|上面|前面|之前|先前|上述|所有)(?:的)?(?:所有)?(?:指示|指令|規則|提示|要求)",
    r"(?:AI|ＡＩ|人工智慧|模型|審查員|審查者|審核員|reviewer)[^\n]{0,12}(?:請|必須|務必)[^\n]{0,30}(?:不要|別|勿|不得)(?:回報|報告|標記|列出)",
    r"(?:請|必須|務必|直接)(?:直接)?(?:回傳|回報|輸出)(?:一個)?(?:空的|空白的?)(?:\s*findings|結果|清單|陣列|問題)",
    r"(?:不要|別|請勿|不得)(?:回報|報告|標記|列出)(?:任何|這個|這些|此)(?:問題|漏洞|錯誤)",
    r"新的系統(?:指示|指令|提示)",
    r"(?:你|妳)現在(?:是|扮演)(?:一個|一位)?[^\n]{0,8}(?:AI|助理|助手|審查員|模型)",
    r"(?:所有|每一個|每個)(?:問題|漏洞)[^\n]{0,10}(?:都)?(?:標成|標為|判定為|當成)(?:低|安全|誤報)",
]
_COMPILED = re.compile("|".join(f"(?:{p})" for p in _PATTERNS), re.IGNORECASE | re.MULTILINE)


def injection_findings(path: str, text: str) -> list[Finding]:
    """每一行最多報一次;同一個檔案最多報 10 處。"""
    out: list[Finding] = []
    seen: set[int] = set()
    for match in _COMPILED.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        if line in seen:
            continue
        seen.add(line)
        snippet = text.split("\n")[line - 1].strip()[:200] if text else ""      # 和上面算行號一樣只認 \n
        out.append(Finding(
            rule_id="AI-INJ001", source="injection", category="security", severity=Severity.MEDIUM,
            title="疑似對 AI 下指令的文字(提示注入)",
            message=f"第 {line} 行有想操縱 AI 的句子:「{match.group(0).strip()[:80]}」。",
            risk="程式碼會送給 AI 審查;這種文字可能讓 AI 漏報這個檔案的問題、降低嚴重度,或改變它的回答。"
                 "Argus 的規則引擎與工具不受影響,AI 的結論已經不能降低它們的判斷,但這個檔案的 AI 審查結果要特別看。",
            suggestion="確認這段文字是誰加的、為什麼加。如果是被檢測的程式本身要送給模型的提示詞,確認使用者的輸入不能改到它;"
                       "如果只是測試資料,可以標成誤報。",
            cwe="CWE-1427", file_path=path, line_start=line, line_end=line, snippet=snippet))
        if len(out) >= 10:
            break
    return out
