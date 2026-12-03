"""啟動桌面介面:載入 ui/CodeReviewContent/App.qml(Qt Design Studio 專案)。"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, QTimer, QUrl
from PySide6.QtGui import QIcon
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonInstance, qmlRegisterType
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

from codereview.desktop.settings import Settings
from codereview.storage.db import Store, data_dir

if TYPE_CHECKING:
    from codereview.desktop.backend import Backend

def _find_ui() -> Path:
    """介面檔(Qt Design Studio 的 ui 資料夾)在哪裡:環境變數 CODEREVIEW_UI_DIR、打包後的執行檔旁邊、原始碼資料夾。
    只用 pip 安裝套件時,ui 資料夾不在套件裡(介面要從原始碼資料夾執行),這時回傳原始碼的位置,啟動時會說明找不到。"""
    candidates = []
    if os.environ.get("CODEREVIEW_UI_DIR"):
        candidates.append(Path(os.environ["CODEREVIEW_UI_DIR"]))
    if getattr(sys, "frozen", False):
        candidates.append(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "ui")
    candidates.append(Path(__file__).resolve().parents[3] / "ui")
    for folder in candidates:
        if (folder / "CodeReviewContent" / "App.qml").is_file():
            return folder
    return candidates[-1]


UI_DIR = _find_ui()
MAIN_QML = UI_DIR / "CodeReviewContent" / "App.qml"


class ButtonWatcher(QObject):
    """看每一次滑鼠按下去是不是落在按鈕上;是的話通知後端(側欄的晶體會閃一下白光)。

    只算按鈕(Qt Quick Controls 的 AbstractButton 與它的子類別:按鈕、分頁、選單項目、開關…),
    點在空白處、文字或圖上不算。只觀察,不攔截事件,所以不影響任何操作。
    """

    def __init__(self, backend) -> None:
        super().__init__()
        self._backend = backend

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt 的名稱
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(watched, QQuickWindow):
            try:
                if self.button_at(watched, event.position()) is not None:
                    self._backend.poked.emit()
            except RuntimeError:                    # 視窗或項目正在被刪除
                pass
        return False

    @staticmethod
    def button_at(window: QQuickWindow, point):
        """視窗裡這個位置最上面的項目,往上找到的第一個按鈕;沒有就回傳 None。"""
        item = window.contentItem()
        while True:
            child = item.childAt(point.x(), point.y())
            if child is None:
                break
            point = item.mapToItem(child, point)
            item = child
        while item is not None:
            if item.inherits("QQuickAbstractButton"):
                return item if item.isEnabled() else None
            item = item.parentItem()
        return None


def create_engine(backend: "Backend", on_warnings=None, visible: bool = True) -> QQmlApplicationEngine:
    """建立 QML 引擎並載入主畫面。回傳前若 QML 有錯誤,engine.rootObjects() 會是空的。"""
    from codereview.desktop.backend import Backend

    os.environ.setdefault("QT_LOGGING_RULES", "qt.qml.connections=false")
    os.environ.setdefault("QT_QUICK_CONTROLS_CONF", str(UI_DIR / "qtquickcontrols2.conf"))
    qmlRegisterSingletonInstance(Backend, "CodeReviewBackend", 1, 0, "Backend", backend)
    from codereview.desktop.cellmesh import CellMesh

    qmlRegisterType(CellMesh, "CodeReviewBackend", 1, 0, "CellMesh")     # 網狀圖的函式節點(R5-1)
    QQuickWindow.setTextRenderType(QQuickWindow.TextRenderType.NativeTextRendering)
    engine = QQmlApplicationEngine()
    if on_warnings is not None:
        engine.warnings.connect(lambda items: on_warnings([w.toString() for w in items]))
    engine.addImportPath(str(UI_DIR))
    from codereview.desktop.i18n import Translations

    translations = Translations(UI_DIR)                 # 介面語言:載入畫面之前裝好翻譯器
    translations.apply(backend._settings.values.get("language", "auto"))      # auto:跟著電腦的語言
    translations.engine = engine
    backend._i18n = translations
    backend._qml_engine = engine                     # 整理記憶體時做 JavaScript 的垃圾回收(Backend.tidyMemory)
    engine._translations = translations
    if not visible:
        # 先不要顯示:載入畫面還在的時候,主視窗不該先以一般大小跳出來再放大。準備好之後由呼叫端直接以最大化顯示
        engine.setInitialProperties({"visible": False})
    engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
    watcher = ButtonWatcher(backend)
    engine._button_watcher = watcher                  # 讓它和引擎活得一樣久
    for window in engine.rootObjects():
        window.installEventFilter(watcher)
    _warm_after_first_frame(engine)
    return engine


WARM_MODULES = ("networkx",)  # 開程式時延後匯入的大套件(codereview.lazy),第一次用到之前先在背景匯入


def _warm_after_first_frame(engine) -> None:
    """第一個畫面畫出來之後馬上在背景匯入延後的大套件:不和第一個畫面搶時間,又能在使用者開專案之前做完。"""
    roots = engine.rootObjects()
    if not roots or not hasattr(roots[0], "frameSwapped"):
        warm_imports()
        return
    window = roots[0]
    state = {"done": False}

    def first_frame() -> None:
        # frameSwapped 從繪圖的執行緒排進來:拿掉連線之前,可能已經又排了一次。只做第一次,拿掉連線失敗也不要緊
        if state["done"]:
            return
        state["done"] = True
        try:
            window.frameSwapped.disconnect(first_frame)
        except (RuntimeError, TypeError):
            pass
        warm_imports()

    window.frameSwapped.connect(first_frame)


def warm_imports() -> None:
    """在背景執行緒先匯入延後的大套件。開專案時第一次用到就不用在畫面的執行緒上等(networkx 要零點四秒以上)。
    背景在算的時候縮短讓出 GIL 的間隔,畫面不會因此頓住。"""
    import importlib
    import threading

    from codereview.desktop.backend import quick_handoff

    def work() -> None:
        with quick_handoff():
            for name in WARM_MODULES:
                try:
                    importlib.import_module(name)
                except ImportError:
                    pass                           # 沒有裝就算了:真的用到時會照常報錯
        release_source_cache()

    threading.Thread(target=work, name="warm-imports", daemon=True).start()


def release_source_cache() -> None:
    """PySide6 匯入每個模組時,會用 inspect 讀那個模組的原始碼(檢查有沒有 from __feature__ import),
    讀到的每一行都留在 linecache 裡:開完程式約 800 個檔案、30 MB,之後用不到。清掉;真的要印錯誤的程式行時會再讀。"""
    import linecache

    linecache.clearcache()


def run(store: Store | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("CodeReviewApp")          # 資料夾名稱用這個,不能改(改了找不到舊的紀錄)
    from codereview import incidents

    incidents.install(app)                           # 異常紀錄:當機、Qt 的嚴重錯誤、沒接住的例外(設定 → 異常紀錄)
    app.setApplicationDisplayName("Argus")
    from codereview.desktop import fonts

    fonts.install_fallbacks()                        # macOS、Linux:介面的字型沒裝時,依序換成裝了的(Windows 不做事)
    icon_path = UI_DIR / "CodeReviewContent" / "images" / ("app_icon.ico" if sys.platform == "win32" else "app_icon.png")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    if sys.platform == "win32":
        # 沒有這一行,工作列會把這個視窗和 python.exe 算在一起,顯示 Python 的圖示
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CodeReviewApp.Desktop")
        except (AttributeError, OSError):
            pass
    from codereview import __version__
    from codereview import memory
    from codereview.desktop import splash as splash_screen

    memory.end_children_with_me()                 # 主程式結束時,檢測行程與它開的程式一起結束

    splash = splash_screen.start(__version__)     # 另一個行程:這裡載入時它不會卡
    try:
        splash.step(0.08, "載入檢測引擎")
        from codereview.desktop.backend import Backend as _Backend      # 最花時間的一步:規則、資料流、AI 的程式都在這裡載入
        from codereview.storage.migrate import upgrade

        splash.step(0.38, "開啟檢測紀錄")
        from codereview.desktop import maintenance

        # 上次選了「從備份還原」:要在資料庫打開之前換上,所以只在這裡自己開資料庫時做;
        # 呼叫端傳進來的 store 已經開著(而且可能是別的資料庫),不能在它底下換檔
        restored = maintenance.apply_pending_restore() if store is None else ""
        store = store or Store()
        splash.step(0.50, "整理舊的檢測紀錄")
        upgrade(store)                 # 舊的檢測紀錄:分數用現在的算法重算、補上每個問題第幾版出現
        splash.step(0.62, "讀取設定與專案清單")
        backend = _Backend(store, settings=Settings(data_dir() / "settings.json"), isolate=True)
        if restored:
            backend._notice = restored
        splash.step(0.74, "建立介面(第一次會比較久)")
        engine = create_engine(backend, visible=False)
    except BaseException:
        splash.close()             # 啟動畫面是另一個行程:這裡出錯不關掉的話,它會一直留在螢幕上
        raise
    if not engine.rootObjects():
        splash.close()
        if not MAIN_QML.is_file():
            print(f"找不到介面檔:{MAIN_QML}\n"
                  "Argus 的介面在原始碼資料夾的 ui 裡;只用 pip 安裝套件時沒有介面檔。請從原始碼資料夾執行 main.py,"
                  "或用環境變數 CODEREVIEW_UI_DIR 指到 ui 資料夾。命令列(codereview scan …)不需要介面檔。", file=sys.stderr)
        elif not qt_quick_3d_available():
            print(MISSING_3D, file=sys.stderr)
        else:
            print("QML 載入失敗,請查看上方錯誤訊息。", file=sys.stderr)
        return 1
    splash.step(0.96, "完成")
    window = engine.rootObjects()[0]
    if icon_path.is_file() and hasattr(window, "setIcon"):
        window.setIcon(QIcon(str(icon_path)))
    splash.step(1.0, "完成")
    blend_title_bar(window)
    reveal_when_painted(window, splash.close)
    # 畫面出來一會兒之後,在背景檢查一次新版本(一天最多一次;離線模式、使用者關掉時不查;查不到不吭聲)
    QTimer.singleShot(8000, backend.autoCheckUpdate)
    code = app.exec()
    # 關掉視窗時,背景可能還在算東西(統計、功能地圖、截圖)。先等它們停下來;等不到的話直接結束行程,
    # 不讓 Python 收掉還在跑的執行緒物件(Qt 會當成嚴重錯誤,記成一次當機)
    from codereview.desktop.backend import wait_for_threads

    if not wait_for_threads(3.0):
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    return code


def _dwm_set(window, attribute: int, value: int) -> bool:
    """設定 Windows 桌面視窗管理員的視窗屬性。不是 Windows 或失敗時回傳 False。"""
    if os.name != "nt":
        return False
    try:
        import ctypes

        data = ctypes.c_int(value)
        return ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(window.winId())), attribute, ctypes.byref(data), ctypes.sizeof(data)) == 0
    except (AttributeError, OSError, ValueError):
        return False


def reveal_when_painted(window, close_splash, frames_needed: int = 6, give_up_ms: int = 5000) -> None:
    """主視窗先在看不見的狀態下最大化、把畫面畫好,畫好之後才一次出現,然後收掉載入畫面。

    直接顯示的話會看到三件難看的事:視窗從小放大的系統動畫、第一個畫面畫出來之前的灰底、
    以及載入畫面還沒收掉主視窗就先冒出來。做法(Windows):
      1. 關掉這個視窗的開啟動畫,並把它「遮起來」(DWM cloak:視窗存在、照常繪圖,但螢幕上看不到)。
      2. 最大化顯示。這時候畫面在背後畫。
      3. 畫完幾格之後拿掉遮罩,主視窗一出現就是完整的畫面;再收掉載入畫面。
    其他系統沒有遮罩,退回「畫完幾格才收掉載入畫面」。萬一一直沒有畫(例如顯示卡驅動的問題),
    give_up_ms 之後照樣顯示,不會卡在載入畫面。
    """
    from PySide6.QtGui import QColor

    state = {"frames": 0, "done": False}
    if hasattr(window, "setColor"):
        window.setColor(QColor("#000000"))      # 還沒畫之前的底色:和畫面一樣的黑,不是灰
    _dwm_set(window, 3, 1)                       # DWMWA_TRANSITIONS_FORCEDISABLED:不要從小放大的動畫
    cloaked = _dwm_set(window, 13, 1)            # DWMWA_CLOAK

    def reveal() -> None:
        if state["done"]:
            return
        state["done"] = True
        if cloaked:
            _dwm_set(window, 13, 0)
        window.raise_()
        window.requestActivate()
        QTimer.singleShot(150, close_splash)    # 主視窗已經在螢幕上了,再收載入畫面,中間不會露出桌面

    def painted() -> None:
        state["frames"] += 1
        if state["frames"] >= frames_needed:
            reveal()

    window.frameSwapped.connect(painted)
    window.showMaximized()                       # 一出現就是最大化(保留工作列)
    QTimer.singleShot(give_up_ms, reveal)


def blend_title_bar(window) -> bool:
    """讓視窗最上面的標題列(縮小、放大、關閉那一條)和畫面同一個顏色,看起來是一體的。

    用 Windows 的桌面視窗管理員(DWM)把標題列與邊框設成和畫面背景一樣的黑色、文字設成畫面的字色。
    保留系統原本的三個按鈕與行為(拖曳、貼齊、雙擊放大)。Windows 11 才有這個功能;舊版或其他系統不做任何事。
    """
    if os.name != "nt":
        return False
    try:
        import ctypes

        handle = int(window.winId())
        dwm = ctypes.windll.dwmapi

        def set_attribute(attribute: int, value: int) -> int:
            data = ctypes.c_int(value)
            return dwm.DwmSetWindowAttribute(ctypes.c_void_p(handle), attribute, ctypes.byref(data), ctypes.sizeof(data))

        set_attribute(20, 1)                    # 深色模式:按鈕的圖示變成淺色
        caption = set_attribute(35, 0x00000000)  # 標題列的底色:黑(格式是 0x00BBGGRR),和畫面背景一樣
        set_attribute(36, 0x00F6F4F3)           # 標題文字:畫面的字色 #F3F4F6
        set_attribute(34, 0x00000000)           # 視窗邊框:黑
        return caption == 0
    except Exception:  # noqa: BLE001 - 做不到就維持系統原本的樣子
        return False


MISSING_3D = ("這個 Python 環境的 PySide6 少了 Qt Quick 3D(在 PySide6-Addons 裡),介面的 3D 圖載入不了。"
              "請在這個環境執行:python -m pip install -r requirements.txt"
              "(或在專案資料夾執行 powershell -ExecutionPolicy Bypass -File scripts\\setup.ps1)。")


def qt_quick_3d_available() -> bool:
    """PySide6-Addons 有沒有裝(只裝 PySide6-Essentials 時沒有 Qt Quick 3D,總覽的 3D 圖會讓整個介面載入失敗)。"""
    try:
        import PySide6.QtQuick3D  # noqa: F401
    except ImportError:
        return False
    return True


def main() -> None:
    from codereview.desktop import no_console

    no_console.install()                  # 打包版沒有命令列視窗:叫出來的工具不要一個一個閃出 cmd 視窗
    if getattr(sys, "frozen", False) and not any(a.startswith("--multiprocessing") for a in sys.argv):
        from codereview.desktop import frozen_python

        if frozen_python.looks_like_python(sys.argv):       # 打包後:Argus.exe 被當成 python 呼叫(-m ruff、實測的腳本…)
            raise SystemExit(frozen_python.run(sys.argv))
    if len(sys.argv) > 1 and sys.argv[1] == "--argus-splash":       # 打包成執行檔時,啟動畫面用同一個執行檔開
        from codereview.desktop import splash as splash_screen

        raise SystemExit(splash_screen.serve(sys.argv[2] if len(sys.argv) > 2 else ""))
    if len(sys.argv) > 2 and sys.argv[1] == "--argus-uishot":        # 打包成執行檔時,畫專案畫面的另一個行程也用同一個執行檔
        from codereview.desktop import uishot

        raise SystemExit(uishot._child(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--argus-uilive":        # 可以操作的專案介面(另一個行程)
        from codereview.desktop import uilive

        raise SystemExit(uilive._child(sys.argv[2]))
    # 檢測會在另一個行程執行(multiprocessing 的 spawn);打包成執行檔時需要這一行
    import multiprocessing

    multiprocessing.freeze_support()
    if len(sys.argv) > 2 and sys.argv[1] == "--argus-smoke":         # 冒煙測試:打包好的程式能不能檢測、介面能不能開(見 smoke.py)
        from codereview.desktop import smoke

        raise SystemExit(smoke.run(sys.argv[2]))
    raise SystemExit(run())


if __name__ == "__main__":
    main()
