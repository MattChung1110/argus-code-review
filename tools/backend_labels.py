"""後端(Python)送到介面的短標籤:嚴重度、狀態、檢測方式、評級說明這類固定的字。

介面用 Constants.tx(字) 翻譯它們(qsTranslate 的 "Backend" 情境);tools/i18n.py 把這裡收集到的字
加進 .ts,英文寫在 ui/i18n/backend_en.json。後端組出來的句子(檢測發現的說明、通知)不在這裡。"""
from __future__ import annotations

import importlib
import re
import sys

MODULES = [
    "codereview.models", "codereview.checks.catalog", "codereview.desktop.backend", "codereview.desktop.findings_model",
    "codereview.desktop.featuremap", "codereview.desktop.flowmap", "codereview.desktop.insights", "codereview.desktop.neuro",
    "codereview.findings.gate", "codereview.graph.units", "codereview.knowledge", "codereview.reports.fixloop",
    "codereview.analyzers.change_checks", "codereview.analyzers.config_checks", "codereview.analyzers.external",
    "codereview.ai.redact", "codereview.findings.scoring", "codereview.scan", "codereview.trust.tiers", "codereview.retention",
    "codereview.reports.review_guide", "codereview.trust.change_risk",
]
_HAN = re.compile(r"[一-鿿]")


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in _strings(v)]
    return []


def collect() -> list[str]:
    found: list[str] = []
    for name in MODULES:
        try:
            module = importlib.import_module(name)
        except ImportError as exc:                  # 改名、打錯或少了套件:說出來,不能讓標籤無聲地從翻譯檔消失
            print(f"[backend_labels] 匯入 {name} 失敗,它的標籤沒有收集:{exc}", file=sys.stderr)
            continue
        for attr, value in vars(module).items():
            # AUDIT_ACTIONS:稽核紀錄的動作名稱(可信度頁、歷史頁用 Constants.tx 顯示;R4-1)
            if not attr.isupper() or not re.search(r"(LABELS?|NAMES|GRADES?|VERDICTS?|STAGES|ACTIONS)$", attr):
                continue
            for text in _strings(value):
                if _HAN.search(text) and len(text) <= 40 and text not in found:
                    found.append(text)
    return found


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    for i, text in enumerate(collect()):
        print(i, text)
