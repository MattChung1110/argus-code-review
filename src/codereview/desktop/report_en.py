"""HTML 報告「這份結果可以相信到什麼程度」那一段的英文(第 36 代 R5-1)。

鍵是程式裡的原句樣板(值寫成 {},一個字都不能差;測試會核對它真的出現在程式裡),值是英文,{0}、{1}… 指第幾個值。
比對不到的照原文顯示。
"""
from __future__ import annotations

REPORT: dict[str, str] = {
    # 和上一次檢測的環境哪裡不同(trust/provenance.differences)
    "檢測工具的版本從 {} 換成 {}。": "The app version changed from {0} to {1}.",
    "檢查規則有增減。": "Checks were added or removed.",
    "上次有執行 {},這次沒有。": "{0} ran last time but not this time.",
    "這次多執行了 {}。": "{0} ran this time but not last time.",
    "{} 的版本從 {} 換成 {}。": "{0} changed from version {1} to {2}.",
    "檢測方式不同(快速、標準、深度)。": "The scan mode is different (quick, standard, deep).",
    "{}和上次不同。": "{0} changed since last time.",
    "這次有用 AI 審查,上次沒有。": "AI review ran this time but not last time.",
    "上次有用 AI 審查,這次沒有。": "AI review ran last time but not this time.",
    "AI 模型從 {} 換成 {}。": "The AI model changed from {0} to {1}.",
    "給 AI 的提示版本從 {} 換成 {}。": "The AI prompt version changed from {0} to {1}.",
    # 工具的版本(trust/provenance)
    "內建": "built-in",
    "版本不明": "version unknown",
    "外部程式(版本不明)": "external program (version unknown)",
    # 程式碼送到哪裡(scan._destination)
    "Anthropic 的雲端服務(程式碼會離開這台電腦)": "Anthropic's cloud service (the code leaves this computer)",
    "另一台電腦上的 Ollama({}),程式碼會離開這台電腦": "Ollama on another computer ({0}); the code leaves this computer",
    "這台電腦上的 Ollama({}),程式碼不會離開這台電腦": "Ollama on this computer ({0}); the code stays on this computer",
    "這台電腦上的 {}({}),程式碼不會離開這台電腦": "{0} on this computer ({1}); the code stays on this computer",
    "{}({}),程式碼會離開這台電腦": "{0} ({1}); the code leaves this computer",
    # 架構圖沒有涵蓋什麼(graph/units)
    "單體:一個可以部署的單位": "Monolith: one deployable unit",
    "前後端分離:前端與後端是分開的單位": "Separate front end and back end",
    "多個服務:好幾個可以獨立部署的單位": "Several services that deploy independently",
    "事件驅動:服務之間用訊息佇列溝通": "Event-driven: services talk through message queues",
    "函式庫或腳本:沒有找到可部署的單位": "Library or scripts: no deployable unit found",
    "架構圖與網狀圖只畫每個單位內部的匯入關係。單位之間用 HTTP 呼叫的地方不會畫成連線。":
        "The architecture and network views only draw imports inside each unit. HTTP calls between units are not drawn.",
    "透過訊息佇列傳遞的資料不會出現在資料流分析裡:發送端與接收端被當成沒有關係。":
        "Data passed through message queues does not appear in the data-flow analysis: sender and receiver are treated "
        "as unrelated.",
    "循環依賴的檢查只看得到程式之間的匯入,看不到服務之間互相呼叫形成的循環。":
        "The circular dependency check only sees imports between files, not cycles formed by services calling each other.",
}

# 組進句子裡的中文值(provenance.differences 的設定名稱、本機)
REPORT_PARTS: dict[str, str] = {
    "排除的資料夾": "Excluded folders", "不送給 AI 的路徑": "Paths not sent to AI", "停用的規則": "Disabled rules",
    "品質門檻的規則": "Quality gate rules", "反方審查的開關": "The adversarial review switch",
    "AI 費用上限": "The AI cost cap", "本機": "this computer",
}

# 健康分數的算法(findings/scoring._breakdown 的 formula,整段固定)
FORMULA = (
    "(100 × 12.5 ÷ (12.5 + weighted findings ÷ thousands of lines)) × (1 − architecture discount ÷ 100). "
    "Architecture discount = circular dependencies (2 each, at most 10) + overly complex functions (0.5 each, at most "
    "10). Weights: critical 10, high 5, medium 2, low 0.5. Only verified, confident, unmarked findings count. "
    "12.5 weighted points per thousand lines gives 50; more findings keep lowering the score, but it never sticks at 0."
)

# 送給 AI 之前遮掉的種類(ai/redact.MASK_LABELS 的代碼)
MASK_EN: dict[str, str] = {"secret": "passwords and keys", "email": "email addresses", "phone": "phone numbers",
                           "national_id": "national ID numbers", "card": "card numbers"}

# 報告裡的立體網狀圖與架構圖(reports/exports 的 SVG)
SVG_EN: dict[str, str] = {
    "arch": "Module architecture diagram",
    "neuro": "3D network view: nodes are files, links are imports",
    "empty": "No files to draw.",
}
