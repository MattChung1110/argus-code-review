"""CodeReviewApp:只檢測、不修改的程式碼審查工具。"""

import warnings as _warnings

__version__ = "0.2.1"      # 唯一的版本號:pyproject、安裝檔、關於頁都從這裡來;發版步驟見 docs/RELEASING.md
__author__ = "Chung Chi Cheng"
FEEDBACK_EMAIL = "mattchung1110@gmail.com"
# 專案在 GitHub 的位置:回報問題(Issues)、提出建議與提問(Discussions)都從這裡出發;只改這一行
PROJECT_URL = "https://github.com/MattChung1110/argus-code-review"      # 意見回饋寄到這裡(設定 → 關於與維護)

# 產品名稱:只改這裡和 ui/CodeReview/Constants.qml 的 appName。Argus 是希臘神話裡什麼都看得見的百眼巨人。
APP_NAME = "Argus"
APP_SUBTITLE = "CODE INTELLIGENCE"
APP_TAGLINE = "企業級程式碼審查與風險分析"

# Argus 會解析被檢測專案的 Python 原始碼;那些檔案裡的寫法問題(例如字串裡的 "\s")會讓 Python 印出 SyntaxWarning,
# 那是別人的程式的提醒,不是 Argus 的錯誤,也不該出現在主控台上。真正的問題由 ruff 等檢查回報。
_warnings.filterwarnings("ignore", category=SyntaxWarning)
