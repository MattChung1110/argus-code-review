"""各家服務的金鑰與權杖格式(第 27 代):金鑰檢查(找出來)與送給 AI 之前的遮罩(遮起來)用同一份。

以前遮罩認得 GitHub、Google、Stripe、GitLab 的格式,檢查卻只認 Anthropic、ghp_、Slack:
送給 AI 的時候會遮,但不會被報出來。每一種都要有固定的開頭,才不會把一般的長字串當成金鑰。
"""
from __future__ import annotations

import re

# (服務, 樣式):樣式都以固定的前綴開頭,長度與字元照各家公開的格式
TOKEN_FORMATS: list[tuple[str, str]] = [
    ("Anthropic", r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    ("OpenAI", r"sk-(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{20,}|sk-[A-Za-z0-9]{20}T3BlbkFJ[A-Za-z0-9]{20}"),
    ("GitHub", r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"),
    ("GitLab", r"glpat-[0-9A-Za-z_\-]{20,}"),
    ("Slack", r"xox[abposr]-[A-Za-z0-9-]{10,}|https://hooks\.slack\.com/services/T[A-Z0-9]{6,}/B[A-Z0-9]{6,}/[A-Za-z0-9]{20,}"),
    ("Google", r"AIza[0-9A-Za-z_\-]{35}"),
    ("Stripe", r"(?:sk|rk)_live_[0-9A-Za-z]{16,}"),
    ("SendGrid", r"SG\.[A-Za-z0-9_\-]{22}\.[A-Za-z0-9_\-]{43}"),
    ("npm", r"npm_[A-Za-z0-9]{36}"),
    ("PyPI", r"pypi-AgEIcHlwaS5vcmc[A-Za-z0-9_\-]{50,}"),
    ("Hugging Face", r"hf_[A-Za-z0-9]{34,}"),
    ("Azure 儲存體", r"AccountKey=[A-Za-z0-9+/]{80,}={0,2}"),
    ("Telegram 機器人", r"\b\d{8,10}:AA[A-Za-z0-9_\-]{33}\b"),
    ("Shopify", r"shp(?:at|ca|pa|ss)_[a-fA-F0-9]{32}"),
    ("DigitalOcean", r"do[opr]_v1_[a-f0-9]{64}"),
]

COMBINED = re.compile("|".join(f"(?P<t{i}>{pattern})" for i, (_service, pattern) in enumerate(TOKEN_FORMATS)))
EACH = [re.compile(pattern) for _service, pattern in TOKEN_FORMATS]


def service_of(match: re.Match) -> str:
    """COMBINED 比對到的是哪一家的格式。"""
    return next(TOKEN_FORMATS[i][0] for i in range(len(TOKEN_FORMATS)) if match.group(f"t{i}"))
