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


# 從來沒有檢測過的專案,快速檢測依「固定 + 每個檔案 + 每千行」估(R3-2;R8-1 在 gc 限速後重量)。實測(檢測在另一個行程):
#   樣本 demo_shop 9 個檔案、106 行 → 7.3、8.4 秒;Argus 副本 601 個檔案、96,426 行(翻譯檔不算)→ 67.9、101.2 秒,
#   強制記憶體偏低時 113.5、116.2 秒
MEASURED_QUICK = [(9, 106, 7.3), (9, 106, 8.4), (601, 96_426, 67.9), (601, 96_426, 101.2), (601, 96_426, 113.5),
                  (601, 96_426, 116.2)]


def test_first_quick_estimate_is_within_half_of_the_measured_time():
    for files, lines, actual in MEASURED_QUICK:
        plan = timing.estimate("quick", lines, 0, [], [], files=files)
        assert actual * 0.5 <= plan["seconds"] <= actual * 1.5, (files, lines, plan["seconds"], actual)   # ±50% 以內
        assert not plan["measured"] and "粗估" in plan["basis"] and f"{files:,} 個檔案" in plan["basis"]
        assert list(plan["stages"]) == timing.STAGES and plan["stages"][timing.AI_STAGE] == 0
    # 記憶體夠的時候不少估;途中偏低的那幾次(101–116 秒)最多少估一成多
    assert timing.estimate("quick", 96_426, 0, [], [], files=601)["seconds"] >= 0.85 * 116.2
    # 以前只看行數:9.6 萬行估 40 秒(5 + 96,426 / 2,900),實際 1 分鐘以上
    assert timing.estimate("quick", 96_426, 0, [], [], files=601)["seconds"] > 2 * (5 + 96_426 / 2900)


def test_first_estimate_grows_with_files_and_with_lines():
    base = timing.estimate("quick", 20_000, 0, [], [], files=100)["seconds"]
    assert timing.estimate("quick", 20_000, 0, [], [], files=400)["seconds"] > base        # 檔案多
    assert timing.estimate("quick", 80_000, 0, [], [], files=100)["seconds"] > base        # 行數多
    stages = timing.rough_stages("quick", 400, 80_000)
    assert stages["規則引擎檢測"] == max(stages.values())                                  # 實測最久的是規則引擎
    assert timing.estimate("quick", 159_530, 0, [], [])["seconds"] > 100                   # 不知道檔案數:用行數換算
    quick = timing.base_default("quick", 50_000, 150)                                      # 其他方式至少和快速一樣久,
    assert timing.base_default("dynamic", 50_000, 150) >= quick                            # 也不少於以前的粗估
    assert timing.base_default("standard", 50_000, 150) >= max(quick, 15 + 50_000 / 150)


def test_project_history_overrides_the_rough_model():
    stages = {"探索檔案": 0.5, "解析程式": 2.0, "建立架構圖": 0.5, "規則引擎檢測": 30.0, "資料流與資料庫分析": 10.0,
              "AI 審查": 0.1, "比較差異": 0.1, "儲存結果": 2.0}
    rows = [{"id": 1, "project": 1, "mode": "quick", "loc": 159_530, "files": 483, "seconds": 46, "aiRan": False,
             "stages": stages}]
    plan = timing.estimate("quick", 159_530, 0, rows, rows, files=483)
    assert plan["stages"]["規則引擎檢測"] == 34.5 and "各步驟" in plan["basis"]           # 這個專案量到的 30 秒再加 15%
    assert plan["seconds"] < 70
    # 舊的紀錄只有總時間:依總時間,照模型的比例分給各步驟
    bare = [{**rows[0], "stages": {}}]
    plan = timing.estimate("quick", 159_530, 0, bare, bare, files=483)
    assert abs(plan["seconds"] - 46 * timing.STAGE_MARGIN) <= 1 and "上次實際" in plan["basis"]
    assert plan["stages"]["規則引擎檢測"] == max(plan["stages"].values())


def test_scan_desk_estimate_uses_the_file_count(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend._preview = {"root": str(tmp_path), "files": 2, "lines": 4000, "busy": False,
                        "hashes": {"a.py": ["h1", 2000], "b.py": ["h2", 2000]}}
    few = backend._timing_plan("quick")
    backend._preview = {**backend._preview, "files": 200, "hashes": {f"m{i}.py": [f"h{i}", 20] for i in range(200)}}
    many = backend._timing_plan("quick")
    assert many["seconds"] > few["seconds"] and "200 個檔案" in many["basis"]


def test_scan_progress_shows_elapsed_time_next_to_the_percentage():
    import json
    from pathlib import Path

    ui = Path(__file__).resolve().parents[1] / "ui"
    qml = (ui / "CodeReviewContent" / "ScanProgress.qml").read_text(encoding="utf-8")
    assert 'qsTr("經過 %1").arg(page.clockText(page.elapsedSeconds))' in qml
    assert "Backend.scanClock.seconds" in qml
    assert json.loads((ui / "i18n" / "en.json").read_text(encoding="utf-8"))["經過 %1"] == "%1 elapsed"
    assert '"seconds": 72' in (ui / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")


def test_scan_clock_seconds_count_from_the_start(store):
    import time

    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    assert backend._scan_clock()["seconds"] == 0
    backend._state, backend._scan_started, backend._scan_estimate = "scanning", time.monotonic() - 135, (300, "")
    backend._stages, backend._scan_plan = [], {}
    assert backend._scan_clock()["seconds"] == 135
