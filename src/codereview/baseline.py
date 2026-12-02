"""基準檔(第 24 代):舊專案導入時,先把現在的問題記成基準,之後只看「基準之外新出現的」。

    codereview scan . --write-baseline ../argus-baseline.json     # 記下現在所有還沒處理的問題(檔案不能放在專案裡)
    codereview scan . --baseline argus-baseline.json --gate       # 只有新出現的嚴重、高風險問題才擋

基準檔只存問題的指紋(規則、檔案、所在的函式、那一行的內容算出來的雜湊)與數量,不存程式碼。
程式改了那一行,指紋就變了,會被當成新的問題:這是故意的,改過的地方要重新看過。
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

FORMAT = "argus-baseline"
VERSION = 1
BLOCKING = ("critical", "high")


def write(path: Path | str, findings: list[dict]) -> int:
    """把還沒處理的問題(標成誤報、接受風險的不算;僅供參考的不算)寫成基準檔。回傳筆數。"""
    prints = sorted({f["fingerprint"] for f in findings if not f.get("mark") and f.get("verified", True)})
    data = {"format": FORMAT, "version": VERSION, "created": datetime.now(UTC).isoformat(timespec="seconds"),
            "count": len(prints), "fingerprints": prints}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(prints)


def load(path: Path | str) -> set[str]:
    """讀基準檔。格式不對時丟 ValueError(說清楚哪裡不對)。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"讀不到基準檔:{exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"基準檔不是 JSON:{exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("fingerprints"), list):
        raise ValueError("這不是 Argus 的基準檔(用 --write-baseline 產生)。")
    if int(data.get("version", 0)) > VERSION:
        raise ValueError(f"基準檔是比較新的格式(第 {data.get('version')} 版),請更新 Argus。")
    return {str(p) for p in data["fingerprints"]}


def new_findings(findings: list[dict], known: set[str]) -> list[dict]:
    """基準之外的問題(標記過的、僅供參考的不算)。"""
    return [f for f in findings if f["fingerprint"] not in known and not f.get("mark") and f.get("verified", True)]


def blocking(new: list[dict]) -> list[dict]:
    return [f for f in new if f.get("severity") in BLOCKING]
