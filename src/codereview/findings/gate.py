"""品質門檻:這次檢測算通過、警告還是失敗。規則公開、每個專案可以設定,結果一定附上原因。

可以設定的項目(見 POLICY_DEFAULTS):
  fail_on    什麼情況算失敗
             new_critical  這次新增了嚴重問題(預設。舊專案不會一上來就全部不通過)
             any_critical  只要還有嚴重問題沒處理
             new_high      這次新增了嚴重或高風險問題
  min_score  健康分數低於這個數字就失敗(0 表示不看分數)
  tiers      算進門檻與分數的可信度:all(全部,預設)或 solid(只算「已確認」與「很可能」)

每次檢測會把當時用的規則存進結果裡。門檻設定的變更會進稽核紀錄。
"""
from __future__ import annotations

from codereview.findings.diff import DiffResult
from codereview.findings.scoring import counted
from codereview.models import Finding, Severity

RESULT_LABELS = {"pass": "通過", "warn": "警告", "fail": "失敗"}
SCORE_DROP_LIMIT = 3.0
POLICY_DEFAULTS = {"fail_on": "new_critical", "min_score": 0.0, "tiers": "all"}
FAIL_ON_LABELS = {"new_critical": "這次新增了嚴重問題", "any_critical": "只要還有嚴重問題",
                  "new_high": "這次新增了嚴重或高風險問題"}


def normalize(policy: dict | None) -> dict:
    """把專案設定裡的值整理成合法的門檻規則。"""
    policy = {**POLICY_DEFAULTS, **(policy or {})}
    if not isinstance(policy["fail_on"], str) or policy["fail_on"] not in FAIL_ON_LABELS:   # ["new_high"] 這類
        policy["fail_on"] = POLICY_DEFAULTS["fail_on"]
    if policy["tiers"] not in ("all", "solid"):
        policy["tiers"] = "all"
    try:
        policy["min_score"] = min(100.0, max(0.0, float(policy["min_score"])))
    except (TypeError, ValueError):
        policy["min_score"] = 0.0
    return {key: policy[key] for key in POLICY_DEFAULTS}


def describe(policy: dict) -> str:
    policy = normalize(policy)
    text = f"失敗條件:{FAIL_ON_LABELS[policy['fail_on']]}"
    if policy["min_score"]:
        text += f",或健康分數低於 {policy['min_score']:g}"
    return text + (";只計入「已確認」與「很可能」的問題。" if policy["tiers"] == "solid" else ";所有問題都計入。")


def _change_reasons(diff: DiffResult, all_critical: int, policy: dict, health: float,
                    previous_health: float | None) -> list[dict]:
    """和上一次比:新增的嚴重、高風險、循環依賴,還沒處理的嚴重問題,分數掉太多。"""
    reasons: list[dict] = []
    fresh = counted(diff.new + diff.reappeared)
    critical = sum(1 for f in fresh if f.severity == Severity.CRITICAL)
    high = sum(1 for f in fresh if f.severity == Severity.HIGH)
    cycles = sum(1 for f in fresh if f.rule_id == "ARCH001")
    if critical:
        reasons.append({"level": "fail", "text": f"這次新增了 {critical} 個嚴重問題。"})
    if high:
        reasons.append({"level": "fail" if policy["fail_on"] == "new_high" else "warn",
                        "text": f"這次新增了 {high} 個高風險問題。"})
    if cycles:
        reasons.append({"level": "warn", "text": f"這次新增了 {cycles} 組循環依賴。"})
    remaining = all_critical - critical
    if remaining > 0:
        reasons.append({"level": "fail" if policy["fail_on"] == "any_critical" else "warn",
                        "text": f"還有 {remaining} 個嚴重問題沒有處理。"})
    if previous_health is not None and previous_health - health > SCORE_DROP_LIMIT:
        reasons.append({"level": "warn",
                        "text": f"健康分數從 {previous_health:g} 降到 {health:g},下降超過 {SCORE_DROP_LIMIT:g} 分。"})
    return reasons


def evaluate(findings: list[Finding], diff: DiffResult | None, health: float,
             previous_health: float | None, policy: dict | None = None,
             self_check_ok: bool = True, lost_checks: list[str] | None = None) -> dict:
    """沒有上一次可比時,以「目前是否有嚴重問題」判斷。self_check_ok:這次的自我檢查有沒有通過。"""
    policy = normalize(policy)
    reasons: list[dict] = []
    current = counted(findings)
    all_critical = sum(1 for f in current if f.severity == Severity.CRITICAL)
    if diff is None:
        if all_critical:
            reasons.append({"level": "fail", "text": f"有 {all_critical} 個嚴重問題。"})
    else:
        reasons += _change_reasons(diff, all_critical, policy, health, previous_health)
    if policy["min_score"] and health < policy["min_score"]:
        reasons.append({"level": "fail", "text": f"健康分數 {health:g},低於這個專案設定的最低分數 {policy['min_score']:g}。"})
    if lost_checks:
        # 上次有做、這次沒做的檢查:這次「沒有新問題」有一部分是因為沒有檢查
        reasons.append({"level": "warn", "text": "上次有執行、這次沒有執行的檢查:" + "、".join(lost_checks)
                        + "。這些檢查原本抓得到的新問題,這次不會被發現。"})
    if not self_check_ok:
        # 檢查引擎不正常時,「沒有問題」不可信:不能顯示通過
        reasons.append({"level": "warn", "text": "這次檢測前的自我檢查沒有通過,部分檢查引擎可能沒有正常運作,結果可能不完整。"})
    levels = {r["level"] for r in reasons}
    result = "fail" if "fail" in levels else "warn" if "warn" in levels else "pass"
    if not reasons:
        reasons.append({"level": "pass", "text": "沒有新增嚴重或高風險問題,分數也沒有明顯下降。"
                        if diff is not None else "目前沒有嚴重問題。"})
    return {"result": result, "label": RESULT_LABELS[result], "reasons": reasons,
            "policy": policy, "policyText": describe(policy)}
