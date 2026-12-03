"""R3-1:修改進度圖跟著介面語言:篩選選單、結果切換、分類、問題標題、現在的狀態、點開的說明。"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from codereview.desktop.backend import Backend
from codereview.desktop.settings import Settings
from codereview.reports import fixreport

CJK = re.compile(r"[぀-ヿ㐀-鿿]")


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def _looped(store, sample_project, tmp_path) -> tuple[Backend, list[str]]:
    """跑一輪修改:第一個說誤報、第二個說已修正(等重新檢測或退回)、其他沒處理(需要延伸)。"""
    from test_desktop import _scan

    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    _scan(backend, sample_project)
    out = tmp_path / "out"
    out.mkdir()
    template = Path(backend.write_fix_plan(str(out / "r1.md"))).read_text(encoding="utf-8")
    items = fixreport.parse_report(template)["items"]
    first, second = items[0]["fingerprint"], items[1]["fingerprint"]
    filled = (template.replace(f"- 指紋:{first}\n- 結論:未處理",
                               f"- 指紋:{first}\n- 結論:誤報\n- 理由:這個值在進來之前已經被白名單檢查過,不是外部可控的", 1)
              .replace(f"- 指紋:{second}\n- 結論:未處理", f"- 指紋:{second}\n- 結論:已修正", 1))
    (out / "r1_report.md").write_text(filled, encoding="utf-8")
    backend.load_fix_report(str(out / "r1_report.md"))
    backend.applyFixReport()
    return backend, [i["fingerprint"] for i in items]


def _visible(backend: Backend) -> dict:
    """進度圖畫面上會出現的文字(數字、指紋、內部代號不算)。"""
    chart, chosen = backend.progressChart, backend.progressFilter
    return {"groups": [g["label"] for g in chart["groups"]],
            "titles": [i["title"] for g in chart["groups"] for i in g["issues"]],
            "now": [i["now"] for g in chart["groups"] for i in g["issues"]],
            "rounds": [r["text"] for r in chosen["rounds"]],
            "categories": [c["text"] for c in chosen["categories"]],
            "results": [r["label"] for r in chosen["results"]]}


def _card_text(card: dict) -> str:
    """點開的說明裡工具寫的字。嚴重度與時間軸的角色名稱由畫面用 Constants.tx 翻(這裡用同一份 backend_en.json);
    代理自己寫的理由是資料,照原文,不算。"""
    from codereview.desktop.i18n import english_label

    keys = ("title", "categoryLabel", "sourceLabel", "message", "risk", "suggestion", "now")
    lines = [english_label(card["severityLabel"])] + [str(card.get(k, "")) for k in keys]
    for e in card["thread"]:
        lines.append(english_label(e["roleLabel"]))
        lines += [line for line in e["text"].splitlines() if not line.startswith("Reason: ")]
    return " ".join(lines)


def test_progress_chart_in_english_has_no_chinese(qt_app, store, sample_project, tmp_path):
    backend, fingerprints = _looped(store, sample_project, tmp_path)
    chinese = _visible(backend)
    assert chinese["rounds"][0] == "所有輪次" and chinese["categories"][0] == "所有分類"
    assert chinese["results"] == ["全部", "解決", "未解決", "等檢測", "修改中"]
    backend.setLanguage("en")
    english = _visible(backend)
    print(json.dumps(english, ensure_ascii=False, indent=1))
    leftovers = [text for values in english.values() for text in values if CJK.search(text)]
    assert leftovers == []
    assert english["rounds"][:2] == ["All rounds", "Round 1"] and english["categories"][0] == "All categories"
    assert english["results"][0] == "All" and len(english["results"]) == 5
    assert [len(v) for v in english.values()] == [len(v) for v in chinese.values()]
    for fp in fingerprints[:3]:
        card = backend.issueCard(fp)
        assert not CJK.search(_card_text(card)), card
    # 篩選照樣用分類的代號,不受翻譯影響
    category = backend.progressFilter["categories"][1]["value"]
    backend.setProgressFilter(0, "", category)
    assert {g["category"] for g in backend.progressChart["groups"]} == {category}
    # 其他沒有後端翻譯的介面語言退回英文(「所有輪次」這類固定標籤走介面的翻譯檔,這裡不看:測試裡裝的翻譯檔不一定是日文)
    backend.setLanguage("ja")
    shown = _visible(backend)
    assert shown["results"] == english["results"] and shown["rounds"][1:] == english["rounds"][1:]


def test_progress_chart_in_traditional_chinese_is_unchanged(qt_app, store, sample_project, tmp_path):
    backend, fingerprints = _looped(store, sample_project, tmp_path)
    backend.setLanguage("zh_TW")
    full = backend._progress()
    chart = backend.progressChart
    assert [g["label"] for g in chart["groups"]] == [g["label"] for g in full["groups"]]
    assert [i["title"] for g in chart["groups"] for i in g["issues"]] == [i["title"] for g in full["groups"] for i in g["issues"]]
    assert [i["now"] for g in chart["groups"] for i in g["issues"]] == [i["now"] for g in full["groups"] for i in g["issues"]]
    chosen = backend.progressFilter
    assert chosen["rounds"] == [{"value": 0, "text": "所有輪次"}, {"value": 1, "text": "第 1 輪"}]
    assert chosen["categories"][0] == {"value": "", "text": "所有分類"}
    assert [r["label"] for r in chosen["results"]] == ["全部", "解決", "未解決", "等檢測", "修改中"]
    assert backend.issueCard(fingerprints[0])["now"] == "誤報"
    assert "需要延伸" in [i["now"] for g in chart["groups"] for i in g["issues"]]
    row = next(r for r in backend.findings.all_rows() if r["fingerprint"] == fingerprints[0])
    assert backend.issueCard(fingerprints[0])["title"] == row["title"]


def test_loop_states_and_decisions_have_english():
    """修改循環的狀態(waiting)與時間軸上工具寫的決定、重新檢測的句子都有英文;繁體中文原樣。"""
    from codereview.desktop.i18n import english_label
    from codereview.desktop.sentences import loop_text
    from codereview.reports import fixloop

    source = (Path(__file__).resolve().parents[1] / "src/codereview/reports/fixloop.py").read_text(encoding="utf-8")
    waiting = {re.sub(r"\{[^{}]*\}", "3", w) for w in re.findall(r'"waiting": f?"([^"]+)"', source)}
    waiting -= set(fixloop.PROGRESS_RESULTS.values())          # 進度圖的結果切換另外翻(fixpack_en.PROGRESS_RESULTS)
    assert any("3 輪沒解決" in w for w in waiting)
    for text in waiting:
        english = loop_text(text, "en")
        english = english if english != text else english_label(text)
        assert not CJK.search(english), text
    note = "理由夠具體,標記為誤報。理由會寫進標記與稽核紀錄。"
    replies = [fixloop.reply_text({"verdict": "rejected", "note": "回報說已修正,但檔案裡被標記的那一行沒有改變。退回下一輪。"}),
               fixloop.reply_text({"verdict": "skip", "claimed": "open"}),
               fixloop.reply_text({"verdict": "recheck"}),
               fixloop.reply_text({"verdict": "recheck", "gaps": ["沒有測試結果", "沒有寫根本原因"]}),
               f"採用:{note}"]
    threads = {"a": [{"role": "decision", "kind": "back", "text": replies[0], "scan_id": 1, "round": 1}],
               "b": [{"role": "decision", "kind": "rescan", "text": replies[2], "scan_id": 1, "round": 1}]}
    states = {"a": {"followup": True, "round": 1}, "b": {"waiting": "等重新檢測", "round": 1}}
    rescans = [e["text"] for e in fixloop.rescan_entries(states, threads, {"a", "b"}, 2)]
    rescans += [e["text"] for e in fixloop.rescan_entries(states, threads, {"a"}, 2)]
    assert any("次檢測" in t for t in rescans) and any("消失" in t for t in rescans)
    for text in replies + rescans:
        assert not CJK.search(loop_text(text, "en")), text
        assert loop_text(text, "zh_TW") == text
    assert loop_text(f"採用:{note}", "en") == ("Accepted: The reason is specific enough; marked as a false positive. "
                                               "The reason goes into the mark and the audit log.")
