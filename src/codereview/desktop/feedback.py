"""意見回饋:寄信給作者,信裡只帶版本與環境,不帶任何程式碼、路徑或金鑰。

用使用者自己的郵件程式寄(mailto:),Argus 不會自己連網路送出任何東西;
沒有設定郵件程式的人可以複製回饋資訊,貼到網頁信箱。
"""
from __future__ import annotations

import platform
import urllib.parse

from codereview import APP_NAME, FEEDBACK_EMAIL, PROJECT_URL, __author__, __version__


def info(language: str) -> dict:
    from codereview import release_notes

    return {"app": APP_NAME, "version": __version__, "build": release_notes.CURRENT["build"],
            "system": f"{platform.system()} {platform.release()} ({platform.machine()})", "language": language}


def body(language: str) -> str:
    """信的範本:要寫的三段,加上版本與環境(不含程式碼、路徑、金鑰、專案名稱)。"""
    data = info(language)
    return "\n".join([
        "What happened / 發生了什麼:", "", "",
        "What you expected / 原本預期:", "", "",
        "Steps to reproduce / 怎麼重現:", "", "",
        "---",
        f"{data['app']} {data['version']} (build {data['build']})",
        f"System: {data['system']}",
        f"Language: {data['language']}",
        "(You can attach a diagnostics pack from Settings → About; it contains no code. / "
        "可以附上「設定 → 關於與維護」匯出的診斷包,裡面沒有任何程式碼。)",
    ])


def mailto(language: str) -> str:
    data = info(language)
    subject = f"[{data['app']} feedback] {data['version']} (build {data['build']})"
    query = urllib.parse.urlencode({"subject": subject, "body": body(language)}, quote_via=urllib.parse.quote)
    return f"mailto:{FEEDBACK_EMAIL}?{query}"


def issue_url(language: str) -> str:
    """在 GitHub 回報問題:打開「錯誤回報」表單,預先填好版本、系統與介面語言(不帶程式碼、路徑、專案名稱)。"""
    data = info(language)
    query = urllib.parse.urlencode({"template": "bug_report.yml",
                                    "version": f"{data['version']} (build {data['build']})",
                                    "windows": f"{data['system']}, {data['language']}"}, quote_via=urllib.parse.quote)
    return f"{PROJECT_URL}/issues/new?{query}"


DISCUSSIONS = {"idea": "ideas", "question": "q-a"}


def discussion_url(kind: str) -> str:
    """提出建議(Ideas)或提問(Q&A):GitHub Discussions 的新文章頁。"""
    return f"{PROJECT_URL}/discussions/new?category={DISCUSSIONS.get(kind, 'general')}"


def clipboard_text(language: str) -> str:
    return f"To: {FEEDBACK_EMAIL}\n\n{body(language)}"


AUTHOR = __author__
