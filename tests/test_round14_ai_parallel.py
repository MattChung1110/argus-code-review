"""AI 審查同時送出好幾個檔案(開關,預設關閉):結果要和一個一個送相同,費用上限與單一檔案失敗的處理也要對。"""
from __future__ import annotations

import re
import threading
import time

import pytest
from PySide6.QtWidgets import QApplication

from codereview.ai.providers import Usage
from codereview.desktop.settings import AI_PARALLEL_FILES, Settings
from codereview.scan import ScanOptions, run_scan
from codereview.storage.db import Store


class Provider:
    """測試用的 AI:每個檔案回報一個問題(第 1 行),可以設定每次要等多久、每次多少錢、哪個檔案要失敗。"""
    name = "fake"
    model = "fake"

    def __init__(self, delay: float = 0.0, cost: float = 0.0, fail: str = ""):
        self.delay, self.cost, self.fail = delay, cost, fail
        self.lock = threading.Lock()
        self.running = self.peak = 0
        self.asked: list[str] = []

    def complete_json(self, system: str, user: str, schema: dict):
        path = re.match(r"檔案:(\S+)", user)                 # 審查一個檔案的請求;其他的請求(例如寫摘要)不算
        name = path.group(1) if path else ""
        with self.lock:
            self.running += 1
            self.peak = max(self.peak, self.running)
            if name:
                self.asked.append(name)
        try:
            time.sleep(self.delay)
            if self.fail and name == self.fail:
                raise RuntimeError("rate limited")
            first = next((line for line in user.splitlines() if re.match(r"\s*1\s*[|:│]", line)), "")
            evidence = re.sub(r"^\s*1\s*[|:│]\s?", "", first).strip()
            findings = [{"title": "測試用的問題", "category": "logic", "severity": "medium", "line_start": 1, "line_end": 1,
                         "evidence": evidence, "message": "m", "confidence": 0.9}] if evidence else []
            return {"findings": findings}, Usage(10, 5, self.cost if name else 0.0)
        finally:
            with self.lock:
                self.running -= 1


def _scan(tmp_path, project, name: str, provider: Provider, **options):
    store = Store(f"sqlite:///{(tmp_path / (name + '.db')).as_posix()}")
    result = run_scan(project, store, mode="standard", provider=provider, options=ScanOptions(**options))
    rows = [(f.rule_id, f.file_path, f.line_start, f.title, f.verified) for f in result.findings]
    return result, rows


def test_default_is_one_file_at_a_time(tmp_path, sample_project):
    provider = Provider(delay=0.03)
    _scan(tmp_path, sample_project, "default", provider)
    assert ScanOptions().ai_parallel == 1 and provider.peak == 1 and len(provider.asked) >= 2


def test_parallel_gives_the_same_result_and_really_overlaps(tmp_path, sample_project, monkeypatch):
    # 記憶體充足的情況(測試機剩下的記憶體可能低於保留值,那時會自動改成一個一個送,另有測試)
    monkeypatch.setattr("codereview.memory.safe_workers", lambda wanted, per_worker: wanted)
    slow, fast = Provider(delay=0.5), Provider(delay=0.5)      # 每個檔案等久一點:理論差距遠大於 0.2 秒的門檻,負載高也穩
    started = time.monotonic()
    one, rows_one = _scan(tmp_path, sample_project, "one", slow)
    sequential = time.monotonic() - started
    started = time.monotonic()
    many, rows_many = _scan(tmp_path, sample_project, "many", fast, ai_parallel=4)
    together = time.monotonic() - started
    assert rows_one == rows_many and any(rule.startswith("AI-") for rule, *_rest in rows_one)     # 內容與順序都相同
    assert sorted(slow.asked) == sorted(fast.asked)                                              # 送出去的檔案一樣
    assert (one.usage.input_tokens, one.usage.output_tokens) == (many.usage.input_tokens, many.usage.output_tokens)
    assert one.health == many.health
    assert slow.peak == 1 and 2 <= fast.peak <= 4                                                # 真的同時在跑,而且不超過上限
    assert together < sequential - 0.2


def test_cost_cap_with_parallel_overshoots_by_at_most_the_files_in_flight(tmp_path, sample_project):
    one_by_one, at_once = Provider(cost=1.0), Provider(cost=1.0, delay=0.05)
    first, rows_first = _scan(tmp_path, sample_project, "cap1", one_by_one, cost_cap_usd=1.0)
    second, rows_second = _scan(tmp_path, sample_project, "cap4", at_once, cost_cap_usd=1.0, ai_parallel=4)
    assert len(one_by_one.asked) == 1                                        # 一個一個送:第一個就到上限
    assert 1 <= len(at_once.asked) <= 4                                      # 同時送:最多多出已經在路上的那幾個
    assert any(rule == "AI-CAP" for rule, *_r in rows_first)
    if len(at_once.asked) < _reviewable_count(tmp_path, sample_project):
        assert any(rule == "AI-CAP" for rule, *_r in rows_second)            # 還有檔案沒送:一樣要標出來
    assert second.usage.cost_usd == float(len(at_once.asked))                # 已經送出的都有算進費用


def _reviewable_count(tmp_path, project) -> int:
    counter = Provider()
    _scan(tmp_path, project, "count", counter)
    return len(counter.asked)


def test_one_failing_file_does_not_stop_the_others(tmp_path, sample_project):
    probe = Provider()
    _scan(tmp_path, sample_project, "probe", probe)
    victim = sorted(probe.asked)[0]
    provider = Provider(fail=victim, delay=0.02)
    _result, rows = _scan(tmp_path, sample_project, "fail", provider, ai_parallel=4)
    failed = [path for rule, path, *_r in rows if rule == "AI-FAIL"]
    assert failed == [victim]
    assert len(provider.asked) == len(probe.asked)                           # 其他檔案照樣審查


def test_setting_switch_is_off_by_default_and_persists(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings(path)
    assert settings.ai_parallel == 1
    settings.update(ai_parallel="1")
    assert Settings(path).ai_parallel == AI_PARALLEL_FILES == 4
    settings.update(ai_parallel="0")
    assert Settings(path).ai_parallel == 1


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_backend_switch(qt_app, store, tmp_path):
    from codereview.desktop.backend import Backend

    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    assert backend.aiParallel is False and backend.aiParallelFiles == 4
    backend.setAiParallel(True)
    assert backend.aiParallel is True and Settings(tmp_path / "settings.json").ai_parallel == 4
    backend.setAiParallel(False)
    assert backend.aiParallel is False


def test_parallel_falls_back_to_one_at_a_time_when_memory_is_low(tmp_path, sample_project, monkeypatch):
    monkeypatch.setattr("codereview.memory.safe_workers", lambda wanted, per_worker: 1)
    provider = Provider(delay=0.05)
    _scan(tmp_path, sample_project, "low", provider, ai_parallel=4)
    assert provider.peak == 1
