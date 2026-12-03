import os
import shutil

import pytest
from factories import FIXTURES

from codereview.storage.db import Store

import atexit  # noqa: E402
import tempfile  # noqa: E402

os.environ["CODEREVIEW_HOME"] = tempfile.mkdtemp(prefix="codereview-tests-")   # never the real per-user folder
os.environ.setdefault("CODEREVIEW_LANG", "zh_TW")    # 介面語言「跟著電腦」:測試固定用繁體中文,不受這台電腦的語言影響
atexit.register(shutil.rmtree, os.environ["CODEREVIEW_HOME"], ignore_errors=True)   # 測試跑完把這個暫存資料夾清掉
os.environ["CODEREVIEW_OFFLINE"] = "1"      # 測試不連網
os.environ["CODEREVIEW_SKIP_TOOLS"] = "mypy"  # 測試不跑 mypy(太慢)
os.environ["CODEREVIEW_NO_TOUR"] = "1"     # 測試不跳出第一次使用的導覽


def _memory_keyring() -> None:
    """macOS、Linux 的金鑰存在系統鑰匙圈:測試改用記憶體裡的鑰匙圈,不碰這台電腦真正的鑰匙圈
    (CI 的 Linux 主機也沒有鑰匙圈)。Windows 用 DPAPI 加密檔案,存在暫存的 CODEREVIEW_HOME,不需要換。"""
    import sys

    if sys.platform == "win32":
        return
    try:
        import keyring
        from keyring.backend import KeyringBackend
    except ImportError:
        return

    class MemoryKeyring(KeyringBackend):
        priority = 1
        store: dict = {}

        def get_password(self, service, username):
            return self.store.get((service, username))

        def set_password(self, service, username, password):
            self.store[(service, username)] = password

        def delete_password(self, service, username):
            self.store.pop((service, username), None)

    keyring.set_keyring(MemoryKeyring())


_memory_keyring()

# 公開版(scripts/export_public.py 匯出的)沒有內部的進化紀錄與量測工具(docs/evolution、scripts/evolve…):
# 測這些內部檔案的測試只在開發用的儲存庫跑,公開版略過
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV_REPO = os.path.isdir(os.path.join(ROOT, "scripts", "evolve")) and os.path.isdir(os.path.join(ROOT, "docs", "evolution"))
DEV_ONLY_MODULES = ["test_evolve_measure.py", "test_evolve_run002.py", "test_evolve_run003.py", "test_gen001_suggest_and_views.py",
                    "test_gen038_r10_probe_frames.py"]
collect_ignore = [] if DEV_REPO else DEV_ONLY_MODULES
# 讀內部檔案(進化紀錄、能力地圖、安全審查紀錄)或用內部量測工具的測試
DEV_ONLY_TESTS = {
    "test_gen038_r101_3d_instancing.py::test_probe_can_walk_the_3d_views_and_reports_peak_memory",
    "test_evolve_run005.py::test_most_clickable_things_have_an_accessible_name",
    "test_evolve_run006.py::test_hard_coded_colors_stay_under_the_level_three_limit",
    "test_evolve_run007.py::test_complex_functions_are_at_most_fifty",
    "test_evolve_run009.py::test_hard_coded_colours_reach_level_four",
    "test_evolve_run010.py::test_complex_functions_keep_going_down",
    "test_evolve_run011.py::test_complex_functions_reach_level_four",
    "test_evolve_run012.py::test_messages_say_what_to_do_next",
    "test_evolve_run013.py::test_nine_in_ten_clickable_things_have_a_name",
    "test_evolve_run014.py::test_no_lint_findings_left",
    "test_evolve_run015.py::test_not_applicable_loading_states_are_listed_and_narrow",
    "test_evolve_run023.py::test_components_have_no_hard_coded_colours",
    "test_evolve_run029.py::test_every_file_in_the_security_review_exists",
    "test_evolve_run029.py::test_every_review_item_has_evidence",
    "test_evolve_run029.py::test_every_test_named_in_the_review_exists",
    "test_evolve_run038.py::test_every_message_says_what_to_do_and_every_control_has_a_name",
    "test_evolve_run039.py::test_diff_tool_is_kept_in_the_repo",
    "test_evolve_run077.py::test_manual_reviews_say_who_checked_and_why",
    "test_gen009_quick_check.py::test_quick_check_steps_include_the_guards",
    "test_gen016.py::test_quick_check_finds_tests_that_use_changed_modules",
    "test_gen026.py::test_detail_offers_filter_by_the_blamed_person",
    "test_gen028.py::test_hundred_round_report_generator",
    "test_gen028.py::test_no_experimental_features_remain_anywhere",
}


def pytest_collection_modifyitems(config, items):
    if DEV_REPO:
        return
    skip = pytest.mark.skip(reason="需要開發用儲存庫裡的內部檔案(docs/evolution、scripts/evolve),公開版沒有")
    for item in items:
        if item.nodeid.split("tests/", 1)[-1].split("[", 1)[0] in DEV_ONLY_TESTS:
            item.add_marker(skip)


@pytest.fixture
def store(tmp_path):
    return Store(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")


@pytest.fixture
def sample_project(tmp_path):
    destination = tmp_path / "project"
    shutil.copytree(FIXTURES / "sample_project_v1", destination)
    return destination


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """Tests must never write into the real per-user data folder (snapshots, tool cache, settings)."""
    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "_home"))


@pytest.fixture(autouse=True)
def _trusted_projects(request, monkeypatch):
    """測試用的專案都是自己做的範例:當作已經信任,不跳出確認。要測信任確認本身的測試加上 real_trust 標記。"""
    if "real_trust" in request.keywords:
        return
    from codereview.desktop.backend import Backend

    monkeypatch.setattr(Backend, "_trusted", lambda self: bool(self._project_path))


@pytest.fixture(autouse=True)
def _fresh_tool_lookup():
    """工具找不找得到(shutil.which)會記兩分鐘;每個測試自己決定工具在不在,不沿用上一個測試的答案。"""
    from codereview.checks import catalog

    catalog._WHICH.clear()
    yield
    catalog._WHICH.clear()


@pytest.fixture(autouse=True)
def _ample_memory(monkeypatch):
    """測試的結果不能看測試機當下剩多少記憶體:預設當作記憶體充足。要測記憶體保護的測試自己再換掉 status。"""
    from codereview import memory

    gb = memory.GB
    monkeypatch.setattr(memory, "status", lambda: {"total": 16 * gb, "available": 10 * gb, "used": gb // 2,
                                                   "reserve": memory.reserve_bytes(16 * gb)})
    memory._last.update(at=0.0, low=False)
