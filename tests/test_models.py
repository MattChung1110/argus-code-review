from factories import make

from codereview.models import Finding, Severity


def test_fingerprint_ignores_line_numbers_and_whitespace():
    a = make(line_start=5, line_end=5)
    b = make(line_start=42, line_end=42, snippet="cur.execute(q  %  x)")
    assert a.fingerprint == b.fingerprint


def test_fingerprint_changes_with_rule_or_code():
    assert make().fingerprint != make(rule_id="B110").fingerprint
    assert make().fingerprint != make(snippet="cur.execute(q, (x,))").fingerprint


def test_severity_weights_and_labels():
    assert [s.weight for s in Severity] == [10, 5, 2, 0.5]
    assert Severity.CRITICAL.label == "嚴重"


def test_to_dict_roundtrip():
    f = make()
    d = f.to_dict()
    assert d["severity"] == "high"
    assert d["fingerprint"] == f.fingerprint
    assert Finding.from_dict(d).fingerprint == f.fingerprint
