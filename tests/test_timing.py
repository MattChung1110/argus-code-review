"""預估檢測時間:按步驟算,依這次要送 AI 的行數與這台電腦量到的速度;寧可多估;檢測中依實際速度修正。"""
from __future__ import annotations

from codereview.desktop import timing

# 實際量到的兩個專案的檢測時間(5,789 行與 42,011 行)
HISTORY = [
    {"id": 1, "project": 1, "mode": "standard", "loc": 5789, "files": 42, "seconds": 761, "aiRan": True, "aiReviewed": 42, "reusedAi": 0},
    {"id": 3, "project": 1, "mode": "standard", "loc": 5789, "files": 42, "seconds": 71, "aiRan": True, "aiReviewed": 42, "reusedAi": 42},
    {"id": 4, "project": 1, "mode": "standard", "loc": 5789, "files": 42, "seconds": 53, "aiRan": True, "aiReviewed": 42, "reusedAi": 42},
    {"id": 12, "project": 2, "mode": "standard", "loc": 42011, "files": 161, "seconds": 5674, "aiRan": True, "aiReviewed": 161, "reusedAi": 0},
    {"id": 13, "project": 1, "mode": "full", "loc": 5789, "files": 42, "seconds": 1530, "aiRan": True, "aiReviewed": 42, "reusedAi": 0},
]


def test_fresh_lines_follow_the_same_reuse_rule_as_the_scan():
    current = {"a.py": ("h1", 100), "b.py": ("h2", 300), "c.py": ("new", 50)}
    previous = {"mode": "standard", "aiRan": True, "aiModel": "claude:m", "model": "claude:m",
                "sha": {"a.py": "h1", "b.py": "old"}, "aiReviewed": ["a.py", "b.py"]}
    assert timing.fresh_lines_now("standard", current, previous)[:2] == (350, 100)        # 只有 a.py 沒改
    assert timing.fresh_lines_now("full", current, previous)[0] == 450                    # 換了檢測方式:全部重審
    assert "別的檢測方式" in timing.fresh_lines_now("full", current, previous)[2]
    assert timing.fresh_lines_now("standard", current, {**previous, "model": "claude:other"})[0] == 450
    assert timing.fresh_lines_now("standard", current, {})[0] == 450
    assert timing.fresh_lines_now("quick", current, previous) == (0, 0, "")


def test_estimate_is_per_stage_and_errs_on_the_long_side():
    project = [row for row in HISTORY if row["project"] == 1]
    # 上一次標準檢測幾乎全部沿用(53 秒);這次換過完整檢測,要全部重審 6,822 行:舊的做法會說 1 分鐘,實際 948 秒
    plan = timing.estimate("standard", 6822, 6822, HISTORY, project, "上一次用的是別的檢測方式")
    assert 948 <= plan["seconds"] <= 948 * 1.6 and plan["measured"] and "6,822 行" in plan["basis"]   # 不少估,多估不超過六成
    assert list(plan["stages"]) == timing.STAGES and abs(sum(plan["stages"].values()) - plan["seconds"]) < 2
    assert plan["stages"][timing.AI_STAGE] > 0.8 * plan["seconds"]
    cached = timing.estimate("standard", 5789, 0, HISTORY, project)
    assert 53 <= cached["seconds"] <= 110                                                   # 全部沿用:一分多鐘
    first = timing.estimate("deep", 5789, 5789, [], [])
    assert not first["measured"] and "粗估" in first["basis"]


def test_recorded_stage_seconds_are_used_next_time():
    stages = {"探索檔案": 1.0, "解析程式": 4.0, "建立架構圖": 2.0, "規則引擎檢測": 20.0, "資料流與資料庫分析": 25.0,
              "AI 審查": 3.0, "比較差異": 2.0, "儲存結果": 3.0}
    rows = [{"id": i, "project": 1, "mode": "standard", "loc": 6000, "files": 40, "seconds": 60, "aiRan": True, "aiReviewed": 40,
             "reusedAi": 40, "stages": stages} for i in (1, 2)]
    plan = timing.estimate("standard", 6000, 0, rows, rows)
    assert plan["stages"]["規則引擎檢測"] == 23.0 and "各步驟" in plan["basis"]            # 20 秒再加 15%
    assert 60 <= plan["seconds"] <= 75


def test_remaining_goes_stage_by_stage_and_switches_to_the_observed_speed():
    plan = {"seconds": 950, "fresh": 6000, "rate": 0.14,
            "stages": {"探索檔案": 2, "解析程式": 6, "建立架構圖": 4, "規則引擎檢測": 20, "資料流與資料庫分析": 28,
                       "AI 審查": 880, "比較差異": 4, "儲存結果": 6}}
    left, how = timing.remaining(plan, "規則引擎檢測", 5)
    assert left == 15 + 28 + 880 + 4 + 6 and "規則引擎檢測" in how
    left, _ = timing.remaining(plan, "規則引擎檢測", 60)                                   # 比預估久:留一成,不顯示 0
    assert left == 2 + 28 + 880 + 4 + 6
    # AI 審查實際比較慢:審了 3,000 行花了 600 秒 → 剩下 3,000 行大約 660 秒(加一成)
    left, how = timing.remaining(plan, "AI 審查", 600, 3000)
    assert 640 <= left <= 700 and "實際的速度" in how
    left, _ = timing.remaining(plan, "儲存結果", 1)
    assert left == 5
