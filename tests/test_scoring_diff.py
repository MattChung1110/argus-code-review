from factories import make

from codereview.findings.diff import compare
from codereview.findings.scoring import health_score, module_risk
from codereview.models import Severity


def test_health_score_formula():
    fs = [
        make(severity=Severity.CRITICAL),
        make(severity=Severity.LOW, rule_id="X"),
        make(severity=Severity.HIGH, rule_id="Y", confidence=0.3),         # 低信心不計
        make(severity=Severity.HIGH, rule_id="Z", mark="false_positive"),   # 誤報不計
    ]
    # 加權 10.5,2000 行 → 密度 5.25 → 100 × 12.5 ÷ 17.75 = 70.4;1 個循環 → 打 98 折
    assert health_score(fs, total_loc=2000, cycles=1, complex_functions=0) == 69.0


def test_health_score_never_negative_and_never_stuck():
    fs = [make(severity=Severity.CRITICAL, rule_id=str(i)) for i in range(20)]
    crowded = health_score(fs, total_loc=100, cycles=5, complex_functions=20)
    one_more = health_score(fs + [make(severity=Severity.CRITICAL, rule_id="more")], total_loc=100, cycles=5,
                            complex_functions=20)
    assert 0 < one_more < crowded < 6            # 問題再多也不會卡在 0:多一個嚴重問題,分數一定往下


def test_module_risk():
    fs = [make(file_path="app/db.py"), make(file_path="app/db.py", rule_id="X", severity=Severity.LOW)]
    assert module_risk(fs, {"app/db.py": "app.db"}) == {"app.db": 5.5}


def test_compare_statuses():
    kept, fixed_one, back = make(rule_id="A"), make(rule_id="B"), make(rule_id="C")
    previous = [kept.to_dict(), fixed_one.to_dict()]
    historic = {back.fingerprint}
    current = [make(rule_id="A", line_start=80), make(rule_id="C"), make(rule_id="D")]

    result = compare(current, previous, historic)

    assert [f.rule_id for f in result.persisting] == ["A"]
    assert [f.rule_id for f in result.reappeared] == ["C"]
    assert [f.rule_id for f in result.new] == ["D"]
    assert [d["rule_id"] for d in result.fixed] == ["B"]
    assert current[0].status == "persisting"
    assert result.summary() == {"new": 1, "persisting": 1, "reappeared": 1, "fixed": 1, "carried": 0}
