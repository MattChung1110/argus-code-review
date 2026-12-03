"""健康分數(0–100)與模組風險。公式公開寫在報告中。"""
from __future__ import annotations

from collections import defaultdict

from codereview.models import Finding, Severity

MIN_CONFIDENCE = 0.6
HALF_DENSITY = 12.5        # 每千行的加權問題數到這個值時,分數是 50
# 算法的說明(畫面與報告顯示;英文在 desktop/report_en.FORMULA,介面靠 notices_en 的 SCAN 表換)
FORMULA = ("(100 × 12.5 ÷ (12.5 + 加權問題數 ÷ 千行數)) × (1 − 架構折扣 ÷ 100)。"
           "架構折扣 = 循環依賴(每組 2,最多 10)+ 過於複雜的函式(每個 0.5,最多 10)。"
           "加權:嚴重 10、高 5、中 2、低 0.5。只計入已驗證、信心足夠、沒有被標記的問題。"
           "每千行加權 12.5 分時是 50 分;問題再多分數會繼續往下,但不會卡在 0 分。")


def counted(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.verified and f.confidence >= MIN_CONFIDENCE and not f.mark]


def _score(weighted: float, total_loc: int, cycles: int, complex_functions: int) -> float:
    density = weighted / max(total_loc / 1000, 1)
    architecture_penalty = min(2 * cycles, 10) + min(0.5 * complex_functions, 10)
    # 100 × 12.5 ÷ (12.5 + 密度):密度 0 是 100 分,12.5 是 50 分,之後越來越低但不會卡在 0。
    # 舊的算法(100 − 8 × 密度)在問題多的專案會一直是 0 分,多一個 bug 分數也不會動,等於看不出變化。
    # 架構扣分用「打折」的:直接相減的話,問題多的專案扣完又會回到 0 分。
    return round(100 * HALF_DENSITY / (HALF_DENSITY + density) * (1 - architecture_penalty / 100), 1)


def health_score(findings: list[Finding], total_loc: int, cycles: int, complex_functions: int) -> float:
    return _score(sum(f.severity.weight for f in counted(findings)), total_loc, cycles, complex_functions)


def score_breakdown(findings: list[Finding], total_loc: int, cycles: int, complex_functions: int) -> dict:
    """健康分數是怎麼算出來的(給畫面與報告顯示,讓人可以自己驗算)。"""
    scored = counted(findings)
    return _breakdown(sum(f.severity.weight for f in scored), len(scored), total_loc, cycles, complex_functions)


def _breakdown(weighted: float, count: int, total_loc: int, cycles: int, complex_functions: int) -> dict:
    density = weighted / max(total_loc / 1000, 1)
    cycle_penalty, complexity_penalty = min(2 * cycles, 10), min(0.5 * complex_functions, 10)
    return {
        "counted": count, "weighted": round(weighted, 1), "kloc": round(max(total_loc / 1000, 1), 2),
        "density": round(density, 2), "densityScore": round(100 * HALF_DENSITY / (HALF_DENSITY + density), 1),
        "densityPenalty": round(100 - 100 * HALF_DENSITY / (HALF_DENSITY + density), 1),
        "cyclePenalty": cycle_penalty, "complexityPenalty": complexity_penalty,
        "score": _score(weighted, total_loc, cycles, complex_functions),
        "formula": FORMULA,
    }


def module_risk(findings: list[Finding], path_to_module: dict[str, str]) -> dict[str, float]:
    risk: dict[str, float] = defaultdict(float)
    for f in counted(findings):
        module = path_to_module.get(f.file_path)
        if module:
            risk[module] += f.severity.weight
    return dict(risk)


# ---------------------------------------------------------------- 評級(A 到 E)
# 分數是連續的數字,差 0.5 分看不出意義;評級把它分成五級,並加上一條規則:
# 還有嚴重或高風險的問題沒解決時,評級有上限(分數再高也不能是 A)。
GRADES = [
    {"letter": "A", "min": 90, "title": "狀況良好", "meaning": "沒有還沒解決的嚴重或高風險問題;剩下的是零星的小問題,或完全沒有。",
     "action": "可以交付。維持現在的做法,每次修改後再檢測一次。"},
    {"letter": "B", "min": 75, "title": "大致良好", "meaning": "沒有還沒解決的嚴重問題;有一些要排時間處理的問題。",
     "action": "排進最近的工作處理,先處理高風險的。"},
    {"letter": "C", "min": 60, "title": "需要留意", "meaning": "有不少確定要處理的問題,或還有嚴重問題沒解決。",
     "action": "上線前先把嚴重與高風險的問題處理完。"},
    {"letter": "D", "min": 40, "title": "風險偏高", "meaning": "問題多,或有三個以上的嚴重問題沒解決。",
     "action": "先停下新功能,集中處理問題。"},
    {"letter": "E", "min": 0, "title": "需要立刻處理", "meaning": "問題的密度很高,程式的狀況不穩定。",
     "action": "不建議上線;從嚴重的問題開始一個一個處理。"},
]
GRADE_RULES = [
    "先依健康分數分級:90 分以上 A、75 分以上 B、60 分以上 C、40 分以上 D、其餘 E。",
    "再看有沒有上限:還有 1 個以上嚴重問題沒解決,最高 C;3 個以上,最高 D;還有高風險問題沒解決,最高 B。",
    "只算「確認的問題」裡還沒解決的。標記為誤報或接受風險的、僅供參考的推測,都不算。",
    "分數與評級會跟著標記即時更新,不用重新檢測。",
]


def letter_of(score: float) -> str:
    return next(g["letter"] for g in GRADES if score >= g["min"])


def grade(score: float, open_critical: int = 0, open_high: int = 0) -> dict:
    """評級。回傳 {letter, title, meaning, action, byScore(只看分數的評級), capped(被上限壓低的原因)}。"""
    order = [g["letter"] for g in GRADES]
    by_score = letter_of(score)
    cap, reason = "A", ""
    if open_critical >= 3:
        cap, reason = "D", f"還有 {open_critical} 個嚴重問題沒解決,評級最高 D"
    elif open_critical >= 1:
        cap, reason = "C", f"還有 {open_critical} 個嚴重問題沒解決,評級最高 C"
    elif open_high >= 1:
        cap, reason = "B", f"還有 {open_high} 個高風險問題沒解決,評級最高 B"
    letter = by_score if order.index(by_score) >= order.index(cap) else cap
    info = next(g for g in GRADES if g["letter"] == letter)
    return {**info, "byScore": by_score, "capped": reason if letter != by_score else "", "score": score}


def _open_rule_count(rows: list[dict], rule_id: str) -> int:
    """還沒被標記、確認的某一條規則的問題有幾個(架構折扣用:循環依賴、過於複雜的函式)。"""
    return sum(1 for d in rows if d["rule_id"] == rule_id and not d.get("mark") and d.get("verified", True))


def live(rows: list[dict], total_loc: int, review_tiers: set[str] | None = None) -> dict:
    """用「現在」的問題清單(含檢測之後才做的標記)算分數與評級。

    rows:問題(dict,mark 是現在的標記);review_tiers:專案設定只算已確認與很可能時,要排除的指紋。
    架構折扣只算還沒被標記的循環依賴與過於複雜的函式:標記為接受風險之後,不應該繼續扣分。
    """
    skip = review_tiers or set()
    rows = [d for d in rows if d["fingerprint"] not in skip]         # 排除的問題連架構折扣也不算
    # 和 counted 同樣的條件,直接用 dict 算:不轉成 Finding(大型專案三萬多筆,轉一次要零點幾秒、上百 MB)。
    # 所以只需要指紋、規則、嚴重程度、是否確認、信心、標記幾個欄位(Store.score_rows 只讀這些)
    scored = [d for d in rows if d.get("verified", True) and d.get("confidence", 1.0) >= MIN_CONFIDENCE and not d.get("mark")]
    cycles, complex_functions = _open_rule_count(rows, "ARCH001"), _open_rule_count(rows, "CPLX002")
    weighted = sum(Severity(d["severity"]).weight for d in scored)
    breakdown = _breakdown(weighted, len(scored), total_loc, cycles, complex_functions)
    critical = sum(1 for d in scored if d["severity"] == "critical")
    high = sum(1 for d in scored if d["severity"] == "high")
    return {**breakdown, "grade": grade(breakdown["score"], critical, high), "openCritical": critical, "openHigh": high}
