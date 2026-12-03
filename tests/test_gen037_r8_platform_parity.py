"""第 37 代 R8-1:macOS 與 Linux 跟 Windows 一樣安全。

1. 檢測行程的記憶體上限(Linux:RLIMIT_DATA;macOS 不執行 rlimit,靠 check())與「主程式結束時子行程一起結束」
   (Linux:PDEATHSIG;macOS:看父行程編號)。Windows 的工作物件不變。
2. 快捷鍵的寫法:macOS 的 Ctrl+K 寫成 ⌘K。
3. Linux 沒裝 Noto Sans CJK TC 時的替代字型。
4. 其他只有 Windows 有的功能(當機事件、減少動畫、標題列)在別的系統不出錯。

在 Windows 上用假的 sys.platform / os.name / 系統呼叫模擬;真的 POSIX 行為在 ubuntu、macOS 的 CI 上跑(skipif)。
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from codereview import memory

ROOT = Path(__file__).resolve().parents[1]
GB, MB = memory.GB, memory.MB


# ---------- 1a. 記憶體上限 ----------

class _FakeResource:
    RLIMIT_DATA = 2
    RLIM_INFINITY = -1

    def __init__(self, soft=-1, hard=-1, fail=False):
        self.limits = {self.RLIMIT_DATA: (soft, hard)}
        self.fail = fail

    def getrlimit(self, kind):
        return self.limits[kind]

    def setrlimit(self, kind, value):
        if self.fail:
            raise ValueError("not allowed")
        self.limits[kind] = value


def test_linux_caps_the_scan_process_with_rlimit_data(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    fake = _FakeResource()
    monkeypatch.setattr(memory, "_resource", lambda: fake)
    assert memory.limit_process_tree(4 * GB) is True
    assert fake.limits[fake.RLIMIT_DATA] == (4 * GB, fake.RLIM_INFINITY)     # 只降軟上限,硬上限不動


def test_linux_cap_respects_a_lower_hard_limit_and_a_stricter_existing_one(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    fake = _FakeResource(soft=-1, hard=2 * GB)
    monkeypatch.setattr(memory, "_resource", lambda: fake)
    assert memory.limit_process_tree(4 * GB)
    assert fake.limits[fake.RLIMIT_DATA] == (2 * GB, 2 * GB)
    stricter = _FakeResource(soft=GB, hard=-1)
    monkeypatch.setattr(memory, "_resource", lambda: stricter)
    assert memory.limit_process_tree(4 * GB)
    assert stricter.limits[stricter.RLIMIT_DATA] == (GB, -1)                 # 原本更嚴:保留


def test_linux_cap_failures_are_quiet(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(memory, "_resource", lambda: _FakeResource(fail=True))
    assert memory.limit_process_tree(4 * GB) is False
    monkeypatch.setattr(memory, "_resource", lambda: SimpleNamespace())        # 沒有 RLIMIT_DATA
    assert memory.limit_process_tree(4 * GB) is False
    monkeypatch.setattr(memory, "_resource", lambda: None)
    assert memory.limit_process_tree(4 * GB) is False
    assert memory.limit_process_tree(0) is False


def test_macos_does_not_pretend_to_cap_memory(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    touched = []
    monkeypatch.setattr(memory, "_resource", lambda: touched.append(1) or _FakeResource())
    assert memory.limit_process_tree(4 * GB) is False and touched == []      # 不設:macOS 不執行,靠 check()


def test_windows_still_uses_job_objects(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    calls = []
    monkeypatch.setattr(memory, "_make_job", lambda flags, limit, keep: calls.append((flags, limit, keep)) or True)
    monkeypatch.setattr(memory, "_resource", lambda: pytest.fail("Windows 不用 rlimit"))
    assert memory.limit_process_tree(3 * GB) and memory.end_children_with_me()
    assert calls == [(0x2200, 3 * GB, "scan"), (0x2000, 0, "gui")]
    assert memory.end_with_parent(1234) == ""                                 # Windows 由工作物件負責


# ---------- 1b. 主程式結束時子行程一起結束 ----------

@pytest.fixture
def no_real_signals(monkeypatch):
    """記下裝了哪些訊號處理,不真的裝(測試行程不能被改)。"""
    handlers = {}
    monkeypatch.setattr(signal, "signal", lambda signum, handler: handlers.__setitem__(signum, handler))
    return handlers


def test_linux_child_asks_the_kernel_for_a_death_signal(monkeypatch, no_real_signals):
    monkeypatch.setattr(sys, "platform", "linux")
    calls = []
    monkeypatch.setattr(memory, "_libc", lambda: SimpleNamespace(prctl=lambda *args: calls.append(args) or 0))
    monkeypatch.setattr(os, "getppid", lambda: 4321)
    monkeypatch.setattr(memory, "_watch_parent", lambda pid: pytest.fail("prctl 成功時不用另外看"))
    assert memory.end_with_parent(4321) == "pdeathsig"
    assert calls == [(memory.PR_SET_PDEATHSIG, int(signal.SIGTERM), 0, 0, 0)]
    assert no_real_signals[signal.SIGTERM] is memory._end_tree_and_exit


def test_linux_parent_gone_before_prctl_ends_right_away(monkeypatch, no_real_signals):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(memory, "_libc", lambda: SimpleNamespace(prctl=lambda *args: 0))
    monkeypatch.setattr(os, "getppid", lambda: 1)                             # 已經被 init 收養
    ended = []
    monkeypatch.setattr(memory, "_end_tree_and_exit", lambda signum, frame: ended.append(signum))
    assert memory.end_with_parent(4321) == "pdeathsig" and ended == [signal.SIGTERM]


def test_linux_without_prctl_and_macos_watch_the_parent(monkeypatch, no_real_signals):
    watched = []
    monkeypatch.setattr(memory, "_watch_parent", watched.append)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(memory, "_libc", lambda: None)
    assert memory.end_with_parent(11) == "watch"
    monkeypatch.setattr(memory, "_libc", lambda: SimpleNamespace(prctl=lambda *args: -1))
    assert memory.end_with_parent(12) == "watch"
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(memory, "_libc", lambda: pytest.fail("macOS 沒有 prctl"))
    assert memory.end_with_parent(13) == "watch"
    assert watched == [11, 12, 13]


def test_not_on_the_main_thread_nothing_is_installed(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")

    def refuse(signum, handler):
        raise ValueError("signal only works in main thread")

    monkeypatch.setattr(signal, "signal", refuse)
    monkeypatch.setattr(memory, "_watch_parent", lambda pid: pytest.fail("裝不了訊號處理就不看"))
    assert memory.end_with_parent(1) == ""


def test_parent_watch_ends_the_tree_when_the_parent_changes(monkeypatch):
    import threading

    monkeypatch.setattr(memory, "WATCH_INTERVAL", 0.01)
    monkeypatch.setattr(os, "getppid", lambda: 1)
    ended = threading.Event()
    monkeypatch.setattr(memory, "_end_tree_and_exit", lambda signum, frame: ended.set())
    memory._watch_parent(4321)
    assert ended.wait(5)


def test_ending_kills_every_descendant_then_itself(monkeypatch):
    killed, sent, exits, handlers = [], [], [], {}

    class Child:
        def __init__(self, name, fail=False):
            self.name, self.fail = name, fail

        def kill(self):
            if self.fail:
                raise RuntimeError("gone")
            killed.append(self.name)

    me = SimpleNamespace(children=lambda recursive=True: [Child("tool"), Child("gone", fail=True), Child("worker")])
    monkeypatch.setattr(memory, "_psutil", lambda: SimpleNamespace(Process=lambda: me))
    monkeypatch.setattr(signal, "signal", lambda signum, handler: handlers.__setitem__(signum, handler))
    monkeypatch.setattr(os, "kill", lambda pid, signum: sent.append((pid, signum)))
    monkeypatch.setattr(os, "_exit", exits.append)
    memory._end_tree_and_exit(signal.SIGTERM, None)
    assert killed == ["tool", "worker"]
    assert handlers[signal.SIGTERM] == signal.SIG_DFL and sent == [(os.getpid(), signal.SIGTERM)]
    assert exits == [128 + int(signal.SIGTERM)]
    monkeypatch.setattr(memory, "_psutil", lambda: None)                      # 沒有 psutil:只結束自己
    memory._end_tree_and_exit(signal.SIGTERM, None)
    assert len(sent) == 2


def test_scan_child_and_feature_child_end_with_the_parent(monkeypatch, tmp_path):
    """真正的檢測子行程(有父行程)會裝上「跟著主程式結束」;直接在主程式裡呼叫時不裝。"""
    import multiprocessing

    from codereview.desktop import scan_process

    asked = []
    monkeypatch.setattr(memory, "end_with_parent", asked.append)
    monkeypatch.setattr(memory, "limit_process_tree", lambda budget: False)
    monkeypatch.setattr(scan_process, "_capture_stderr", lambda: None)
    monkeypatch.setattr(scan_process, "_lower_priority", lambda: None)
    sent = []
    conn = SimpleNamespace(send=sent.append, close=lambda: None)
    cancel = SimpleNamespace(is_set=lambda: True)                              # 第一步就取消:只看準備的部分
    url = f"sqlite:///{(tmp_path / 'db.sqlite').as_posix()}"
    (tmp_path / "proj").mkdir()
    monkeypatch.setattr(multiprocessing, "parent_process", lambda: SimpleNamespace(pid=777))
    try:
        scan_process.child(conn, str(tmp_path / "proj"), "quick", url, None, {}, cancel)
    finally:
        multiprocessing.current_process()._config.pop("daemon", None)
    assert asked == [777] and sent[-1] == ("cancelled", None)
    monkeypatch.setattr(multiprocessing, "parent_process", lambda: None)
    scan_process.child(conn, str(tmp_path / "proj"), "quick", url, None, {}, cancel)
    assert asked == [777]
    source = (ROOT / "src" / "codereview" / "desktop" / "featurejob.py").read_text(encoding="utf-8")
    assert "memory.end_with_parent(parent.pid)" in source


PARENT = textwrap.dedent("""
    import multiprocessing as mp, os, subprocess, sys, time

    def child(path):
        from codereview import memory
        memory.end_with_parent(mp.parent_process().pid)
        tool = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], start_new_session=True)
        with open(path + ".tmp", "w") as handle:
            handle.write(f"{os.getpid()} {tool.pid}")
        os.replace(path + ".tmp", path)
        time.sleep(120)

    if __name__ == "__main__":
        process = mp.get_context("spawn").Process(target=child, args=(sys.argv[1],), daemon=True)
        process.start()
        time.sleep(120)
""")


def _gone(pid: int) -> bool:
    psutil = pytest.importorskip("psutil")
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


@pytest.mark.skipif(sys.platform == "win32", reason="Windows 用工作物件(見 test_round16_modules)")
def test_posix_children_end_when_the_main_program_is_killed(tmp_path):
    script, pids = tmp_path / "parent.py", tmp_path / "pids.txt"
    script.write_text(PARENT, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    parent = subprocess.Popen([sys.executable, str(script), str(pids)], env=env)
    try:
        deadline = time.monotonic() + 60
        while not pids.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert pids.exists(), "子行程沒有啟動"
        child_pid, tool_pid = (int(x) for x in pids.read_text().split())
        os.kill(parent.pid, signal.SIGKILL)                                    # 主程式被直接殺掉(或當掉)
        parent.wait(10)
        deadline = time.monotonic() + 15
        while not (_gone(child_pid) and _gone(tool_pid)) and time.monotonic() < deadline:
            time.sleep(0.2)
        assert _gone(child_pid) and _gone(tool_pid)
    finally:
        if parent.poll() is None:
            parent.kill()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="只有 Linux 執行記憶體的 rlimit")
def test_linux_rlimit_really_stops_a_runaway_allocation():
    code = ("from codereview import memory\n"
            "assert memory.limit_process_tree(400 * memory.MB)\n"
            "try:\n    block = bytearray(800 * memory.MB)\nexcept MemoryError:\n    print('capped')\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=False,
                         env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "capped"


# ---------- 2. ⌘ 快捷鍵 ----------

def test_shortcuts_are_written_the_mac_way_on_macos():
    from codereview.desktop import keys

    mac = {"Ctrl+K": "⌘K", "Ctrl+Shift+Tab": "⇧⌘Tab", "Ctrl+1 … Ctrl+9": "⌘1 … ⌘9",
           "F1  /  Ctrl+/": "F1  /  ⌘/", "Ctrl+,": "⌘,", "Esc": "Esc",
           "已標記為「誤報」。標錯了可以按 Ctrl+Z 復原。": "已標記為「誤報」。標錯了可以按 ⌘Z 復原。",
           "找檔案(Ctrl+F)": "找檔案(⌘F)", "按Ctrl+Z": "按⌘Z", "Press Alt+Meta+X": "Press ⌃⌥X"}
    for text, expected in mac.items():
        assert keys.native(text, "darwin") == expected, text
    for platform in ("win32", "linux"):
        for text in mac:
            assert keys.native(text, platform) == text                         # 其他系統不變
    assert keys.native("CtrlZ and MyCtrl+Z", "darwin") == "CtrlZ and MyCtrl+Z"     # 不是按鍵的字不動
    assert keys.native("", "darwin") == ""


def test_backend_notice_and_key_text_follow_the_system(monkeypatch, store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend._say("已取消標記。按 Ctrl+Z 可以復原。")
    monkeypatch.setattr(sys, "platform", "linux")                              # 在 macOS 的 CI 上也先看非 Mac 的寫法
    assert "Ctrl+Z" in backend.notice and backend.keyText("Ctrl+K") == "Ctrl+K"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert "⌘Z" in backend.notice and "Ctrl" not in backend.notice
    assert backend.keyText("Ctrl+K") == "⌘K"


def test_shortcut_help_and_tooltips_go_through_key_text():
    content = ROOT / "ui" / "CodeReviewContent"
    assert "Backend.keyText(modelData.keys)" in (content / "ShortcutHelp.qml").read_text(encoding="utf-8")
    assert 'Backend.keyText(qsTr("%1(Ctrl+%2)")' in (content / "ProjectHeader.qml").read_text(encoding="utf-8")
    assert 'Backend.keyText(qsTr("找檔案(Ctrl+F)"))' in (content / "LaunchPage.qml").read_text(encoding="utf-8")
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function keyText(keys)" in mock


# ---------- 3. 字型的替代 ----------

@pytest.fixture
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_font_chains_start_with_the_ui_name_and_include_common_cjk_fonts():
    from codereview.desktop import fonts

    assert fonts.chain("text", "win32") == ["Microsoft JhengHei UI"]
    linux = fonts.chain("text", "linux")
    assert linux[0] == "Noto Sans CJK TC" and "WenQuanYi Micro Hei" in linux and "Source Han Sans TC" in linux
    assert linux.index("Noto Sans TC") < linux.index("Noto Sans CJK SC") < linux.index("DejaVu Sans")
    assert fonts.chain("text", "darwin")[0] == "PingFang TC" and fonts.chain("code", "linux")[0] == "DejaVu Sans Mono"
    assert fonts.best("text", ["WenQuanYi Zen Hei", "DejaVu Sans"], "linux") == "WenQuanYi Zen Hei"
    assert fonts.best("text", ["Noto Sans CJK TC", "WenQuanYi Zen Hei"], "linux") == "Noto Sans CJK TC"
    assert fonts.best("text", [], "linux") == "Noto Sans CJK TC"                  # 一個都沒有:交給 Qt


def test_missing_noto_on_linux_substitutes_an_installed_cjk_font(qt_app, capsys):
    from PySide6.QtGui import QFont

    from codereview.desktop import fonts

    used = fonts.install_fallbacks("linux", ["WenQuanYi Micro Hei", "DejaVu Sans", "Liberation Mono"])
    assert used == {"text": "WenQuanYi Micro Hei", "number": "DejaVu Sans", "code": "Liberation Mono"}
    assert QFont.substitutes("Noto Sans CJK TC")[0].lower() == "wenquanyi micro hei"          # Qt 存成小寫
    assert "liberation mono" in [name.lower() for name in QFont.substitutes("DejaVu Sans Mono")]
    assert "方塊" not in capsys.readouterr().err


def test_no_cjk_font_at_all_warns_once_and_keeps_going(qt_app, capsys):
    from codereview.desktop import fonts

    used = fonts.install_fallbacks("linux", ["DejaVu Sans"])
    assert used["text"] == "DejaVu Sans"
    assert "fonts-noto-cjk" in capsys.readouterr().err


def test_font_fallbacks_never_break_startup(monkeypatch, qt_app):
    from PySide6.QtGui import QFontDatabase

    from codereview.desktop import fonts

    assert fonts.install_fallbacks("win32") == {}                                # Windows 不變
    monkeypatch.setattr(QFontDatabase, "families", staticmethod(lambda *a: (_ for _ in ()).throw(RuntimeError("x"))))
    assert fonts.install_fallbacks("linux") == {}
    for name in ("app.py", "splash.py"):
        assert "fonts.install_fallbacks()" in (ROOT / "src" / "codereview" / "desktop" / name).read_text(encoding="utf-8")


# ---------- 4. 其他只有 Windows 有的功能:別的系統不出錯 ----------

@pytest.mark.parametrize("system", ["posix"])
def test_windows_only_features_degrade_quietly_elsewhere(monkeypatch, system):
    from codereview import incidents
    from codereview.desktop import app, backend, no_console

    ran = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: ran.append(a) or pytest.fail("不能呼叫 wevtutil"))
    window = SimpleNamespace(winId=lambda: pytest.fail("不能碰視窗代號"))
    with monkeypatch.context() as patch:
        patch.setattr(os, "name", system)
        crash = incidents._windows_crash_events(time.time())                   # 當機事件:Windows 事件記錄
        motion = backend.system_prefers_reduced_motion()                       # 減少動畫:Windows 的「顯示動畫」
        title = app.blend_title_bar(window)                                    # 標題列和畫面同色:DWM
        cloak = app._dwm_set(window, 14, 1)                                    # 視窗出現前先遮起來:DWM
    assert (crash, motion, title, cloak) == ("", False, False, False) and ran == []
    for platform in ("linux", "darwin"):
        with monkeypatch.context() as patch:
            patch.setattr(sys, "platform", platform)
            assert no_console.has_console() is True and no_console.install() is False   # 不開命令列視窗:只有 Windows
            assert memory.end_children_with_me() is False                       # 工作物件:由 end_with_parent 代替
