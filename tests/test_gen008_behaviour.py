"""第 8 代第 7 輪:補測試(行為比對:每組資料之間把副本還原、記下結果與基準、和基準比)。"""
from __future__ import annotations


def test_restore_puts_the_sandbox_back(tmp_path):
    from codereview.trust import behaviour

    root, sandbox = tmp_path / "root", tmp_path / "box" / "copy"
    root.mkdir()
    sandbox.mkdir(parents=True)
    (root / "a.txt").write_text("原本", encoding="utf-8")
    (sandbox / "a.txt").write_text("被改了", encoding="utf-8")
    (sandbox / "new.txt").write_text("新的", encoding="utf-8")
    (sandbox / "made").mkdir()
    (sandbox / "made" / "x").write_text("x", encoding="utf-8")
    (sandbox.parent / "tmp").mkdir()
    behaviour._restore(root, sandbox, ["a.txt", "new.txt", "made", "../escape.txt", "gone.txt"])
    assert (sandbox / "a.txt").read_text(encoding="utf-8") == "原本"
    assert not (sandbox / "new.txt").exists() and not (sandbox / "made").exists()
    assert not (sandbox.parent / "tmp").exists()


def test_record_sets_baselines_and_marks_unstable():
    from codereview.trust import behaviour

    fn = {"path": "a.py"}
    results = [((fn, "c1", "a.f|1", "in1"), {"h": "h1", "st": "pass"}, {"a.py": [1, 2]}),
               ((fn, "c2", "a.f|2", "in2"), None, {}),
               ((fn, "c3", "a.f|3", "in3"), {"h": "h3", "st": "pass"}, {}),
               ((fn, "c4", "a.f|4", "in4"), {"h": "new", "st": "pass"}, {})]
    baseline = {"a.f|3": {"h": "old", "st": "pass", "inp": "in3"}, "a.f|4": {"h": "x", "st": "timeout", "inp": "in4"}}
    again = {"a.f|3": {"h": "different"}}
    observed, covered, state, seen = {}, {}, {"pending": 0, "ran": 0}, []
    behaviour._record(results, again, baseline, observed, covered, state, seen.append)
    assert state == {"pending": 1, "ran": 3} and covered == {"a.py": {1, 2}} and seen == ["a.py"] * 3
    assert baseline["a.f|1"]["h"] == "h1" and baseline["a.f|3"]["unstable"] is True and "a.f|3" not in observed
    assert baseline["a.f|4"]["h"] == "new"                                 # 基準沒辦法比、這次正常跑完:換成這次的


def test_differing_skips_unstable_and_changed_inputs():
    from codereview.trust import behaviour

    baseline = {"m.f|1": {"h": "a", "st": "pass", "inp": "i"}, "m.f|2": {"h": "a", "st": "pass", "inp": "i", "unstable": True},
                "m.f|3": {"h": "a", "st": "pass", "inp": "old"}, "m.g|1": {"h": "a", "st": "pass", "inp": "i"}}
    observed = {"m.f|1": {"h": "b", "st": "pass", "inp": "i"}, "m.f|2": {"h": "b", "st": "pass", "inp": "i"},
                "m.f|3": {"h": "b", "st": "pass", "inp": "new"}, "m.g|1": {"h": "a", "st": "pass", "inp": "i"}}
    state = {"unstable": 0}
    out = behaviour._differing(set(baseline), baseline, observed, {"m.f": {}, "m.g": {}}, state)
    assert list(out) == ["m.f"] and [c for c, _b, _n in out["m.f"]] == ["1"] and state["unstable"] == 1
