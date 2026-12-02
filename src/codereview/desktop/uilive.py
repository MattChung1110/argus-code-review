"""在另一個行程裡跑專案真正的介面,嵌進 Argus 的功能地圖,可以直接操作;按下按鈕就告訴 Argus 是哪一顆。

專案永遠只讀不寫:先把 QML 專案資料夾複製到暫存資料夾,在複本裡替每一顆會呼叫程式(或打開畫面)的按鈕
加上記號屬性 property string argusId: "路徑:行號",再在另一個行程裡載入。
介面的設計尺寸通常比 Argus 的左欄大,所以整個介面等比例縮小放進視窗,滑鼠的位置會自動換算回去。

和 Argus 之間用標準輸入/輸出一行一行溝通:
  子行程 → Argus:  ARGUS-LIVE READY <視窗代碼> <寬> <高>     介面好了,可以嵌進去
                   ARGUS-LIVE CLICK <路徑:行號>              按了一顆有記號的按鈕
                   ARGUS-LIVE FAIL <原因>                    載入失敗
  Argus → 子行程:  select <路徑:行號>                       把這顆按鈕框起來(目前的中心)
                   quit                                     結束

注意:載入 QML 會執行畫面裡的 JavaScript。這是在複本上、另一個行程裡,不接真的後端
(專案有預覽用的假後端就用假的,沒有就給空值),但不是安全沙箱:和在 Qt Design Studio 打開專案是同一件事。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from codereview.desktop import uishot

MARK = "argusId"
DESIGN = (1440, 900)


def main_file(ui_root: Path) -> Path | None:
    """.qmlproject 寫的主畫面(mainFile)。"""
    for project in ui_root.glob("*.qmlproject"):
        found = re.search(r"\bmainFile\s*:\s*\"([^\"]+)\"", project.read_text(encoding="utf-8", errors="replace"))
        if found and (ui_root / found.group(1)).is_file():
            return ui_root / found.group(1)
    return None


def mark_file(text: str, marks: dict[int, str]) -> str:
    """在每顆按鈕開頭那一行的「{」後面加上 property string argusId: "路徑:行號";。"""
    rows = text.split("\n")
    for line, ident in marks.items():
        if 1 <= line <= len(rows):
            row = rows[line - 1]
            brace = row.find("{")
            if brace >= 0:
                rows[line - 1] = row[:brace + 1] + f' property string {MARK}: "{ident}";' + row[brace + 1:]
    return "\n".join(rows)


def prepare(root: Path, start_rel: str, actions: dict[str, list[int]], context_names: list[str]) -> tuple[Path, dict]:
    """複製 QML 專案資料夾、加上記號,回傳 (暫存資料夾, 子行程要的設定)。
    start_rel 是要先顯示的畫面;空字串就用 .qmlproject 的主畫面。actions = {QML 檔的路徑: [按鈕的行號]}。"""
    root = Path(root)
    probe = start_rel or next(iter(actions), "")
    ui_root = uishot.ui_root_of(root, probe) if probe else root
    if uishot._folder_size(ui_root) > uishot.COPY_LIMIT:
        raise RuntimeError("介面資料夾太大(超過 300 MB),沒有複製出來跑。")
    work = Path(tempfile.mkdtemp(prefix="argus-live-"))
    try:
        return work, _fill(work, root, ui_root, start_rel, actions, context_names)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)            # 準備失敗(找不到主畫面、複製失敗):暫存資料夾不能留著
        raise


def _fill(work: Path, root: Path, ui_root: Path, start_rel: str, actions: dict[str, list[int]],
          context_names: list[str]) -> dict:
    """把介面資料夾複製到 work/ui、加上記號,寫好 job.json,回傳子行程要的設定。"""
    copy = work / "ui"

    shutil.copytree(ui_root, copy, ignore=uishot.copy_ignore)
    for rel, lines in actions.items():
        source = root / rel
        try:
            inside = source.relative_to(ui_root)
        except ValueError:
            continue
        target = copy / inside
        if target.is_file():
            target.write_text(mark_file(target.read_text(encoding="utf-8", errors="replace"),
                                        {line: f"{rel}:{line}" for line in lines}), encoding="utf-8")
    start = copy / (root / start_rel).relative_to(ui_root) if start_rel else None
    if start is None:
        found = main_file(ui_root)
        start = copy / found.relative_to(ui_root) if found else None
    if start is None and actions:                                 # 沒有寫主畫面:從按鈕最多的畫面開始
        busiest = max(actions, key=lambda rel: len(actions[rel]))
        try:
            start = copy / (root / busiest).relative_to(ui_root)
        except ValueError:
            start = None
    if start is None:
        raise FileNotFoundError("找不到要先顯示的畫面(.qmlproject 沒有寫 mainFile)。")
    job = {"file": str(start), "imports": [str(copy / p.relative_to(ui_root)) for p in uishot.import_paths(ui_root)],
           "context": context_names,
           "conf": str(copy / "qtquickcontrols2.conf") if (copy / "qtquickcontrols2.conf").is_file() else "",
           "copy": str(copy), "prefix": ui_root.relative_to(root).as_posix()}
    (work / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    return job


def command(work: Path) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--argus-uilive", str(work / "job.json")]
    return [sys.executable, "-m", "codereview.desktop.uilive", str(work / "job.json")]


def environment() -> dict[str, str]:
    env = dict(os.environ)
    source = str(Path(__file__).resolve().parents[2])
    env["PYTHONPATH"] = source + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    return env


_OUTLINE = b"""
import QtQuick
Item {
    id: box
    property string label: ""
    property color tone: "#4FD8EB"
    property bool pulse: false
    z: 1000000
    visible: false
    Rectangle {
        anchors.fill: parent
        anchors.margins: -3
        radius: 6
        color: Qt.rgba(box.tone.r, box.tone.g, box.tone.b, 0.12)
        border.width: 2
        border.color: box.tone
    }
    Rectangle {
        visible: box.pulse
        anchors.centerIn: parent
        width: parent.width + 6 + 14 * ring.t
        height: parent.height + 6 + 14 * ring.t
        radius: 8
        color: "transparent"
        border.width: 2
        border.color: box.tone
        opacity: 1 - ring.t
        QtObject {
            id: ring
            property real t: 0
            NumberAnimation on t { running: box.pulse && box.visible; from: 0; to: 1; duration: 1300; loops: Animation.Infinite }
        }
    }
    Rectangle {
        visible: box.label !== ""
        x: 0
        y: box.height + 6
        width: tag.implicitWidth + 14
        height: 22
        radius: 11
        color: "#0B1218"
        border.width: 1
        border.color: box.tone
        Text { id: tag; anchors.centerIn: parent; text: box.label; color: "#E8F6FA"; font.pixelSize: 12 }
    }
}
"""


def _say(*parts) -> None:
    print("ARGUS-LIVE " + " ".join(str(p) for p in parts), flush=True)


def _errors(component) -> str:
    return " ; ".join(e.toString() for e in component.errors()[:3]).replace("\n", " ")


def _search(item, point, skip: set):
    """最上層、有記號、滑鼠在它範圍內的元件(由上往下找,子元件超出父元件範圍也找得到)。"""
    children = [c for c in item.childItems() if c.isVisible() and c.opacity() > 0.01 and c not in skip]
    children.sort(key=lambda c: c.z())
    for child in reversed(children):
        local = child.mapFromItem(item, point)
        inside = 0 <= local.x() <= child.width() and 0 <= local.y() <= child.height()
        if child.clip() and not inside:
            continue
        found = _search(child, local, skip)
        if found is not None:
            return found
        ident = child.property(MARK)
        if inside and isinstance(ident, str) and ident:
            return child
    return None


def _label_of(item) -> str:
    text = item.property("text")
    return text if isinstance(text, str) and text else (item.property("objectName") or "")


def _make_watch(live: "_Live"):
    """裝在畫面視窗上的事件過濾器:滑鼠移動、按下、離開交給 live.on_event。"""
    from PySide6.QtCore import QObject

    class Watch(QObject):
        def eventFilter(self, obj, event):  # noqa: N802 - Qt 的名稱
            return live.on_event(obj, event)

    return Watch()


class _Live:
    """子行程裡顯示的專案畫面:載入、換畫面、框出滑鼠指著與目前選中的按鈕、回應 Argus 傳來的指令。"""

    def __init__(self, app, job: dict, job_path: str):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QColor
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickItem, QQuickWindow

        self.app, self.job = app, job
        self.engine = QQmlEngine()
        for path in job["imports"]:
            self.engine.addImportPath(path)
        for item in job["context"]:                                  # [名稱, 預設值](舊的格式只有名稱)
            name, value = (item, None) if isinstance(item, str) else item
            self.engine.rootContext().setContextProperty(name, value)
        # 兩種視窗:
        #   專案的主畫面本身是 Window(App.qml 之類):直接用它自己的視窗,不拆開重組。這樣側邊滑入的抽屜、對話框、
        #     綁在 Window 上的東西都和真正執行時一模一樣(拆開重組時抽屜會卡在畫面上)。
        #   單一畫面(Item 或對話框):放進我們自己開的視窗,填滿整個視窗。
        # 大小:Argus 用 QT_SCALE_FACTOR 把整個介面等比例縮小,這裡的視窗邏輯大小仍然接近設計尺寸,字一樣清楚。
        self.host = QQuickWindow()
        self.host.setColor(QColor("#000000"))
        self.stage = QQuickItem(self.host.contentItem())
        self.mounted: list = []                                     # 目前畫面的物件(換畫面時清掉)
        self.cur = {"window": None, "root": None}
        self.outline = QQmlComponent(self.engine)
        self.outline.setData(_OUTLINE, QUrl.fromLocalFile(str(Path(job_path).with_name("ArgusOutline.qml"))))
        # owners:每次換畫面一組(元件、ApplicationWindow 原本的包裝),只留最近兩次的;更早的畫面已經刪掉了
        self.state = {"hover": None, "chosen": "", "boxes": {}, "owners": [[]]}
        self.host.widthChanged.connect(lambda _w: self.fit_stage())
        self.host.heightChanged.connect(lambda _h: self.fit_stage())
        self.watch = _make_watch(self)

    def fit_stage(self) -> None:
        from PySide6.QtQuick import QQuickItem

        self.stage.setWidth(self.host.width())
        self.stage.setHeight(self.host.height())
        root = self.cur["root"]
        if isinstance(root, QQuickItem) and root.parentItem() is self.stage:
            root.setWidth(self.host.width())
            root.setHeight(self.host.height())

    def boxes_for(self, win):
        """每個視窗各有一組框(滑鼠指著的、目前的中心)。"""
        from PySide6.QtGui import QColor

        key = win                      # 用物件本身當鍵:id() 在舊視窗被回收後會被新視窗重用,拿到舊的框
        if key not in self.state["boxes"]:
            hover_box, chosen_box = self.outline.create(), self.outline.create()
            for box, tone in ((hover_box, "#4FD8EB"), (chosen_box, "#FFD166")):
                box.setParentItem(win.contentItem())
                box.setProperty("tone", QColor(tone))
            chosen_box.setProperty("pulse", True)
            self.state["boxes"][key] = (hover_box, chosen_box)
        return self.state["boxes"][key]

    def all_boxes(self) -> set:
        return {box for pair in self.state["boxes"].values() for box in pair}

    def clear_mounted(self) -> None:
        from PySide6.QtQuick import QQuickItem, QQuickWindow
        from shiboken6 import isValid

        for old in self.mounted:
            try:
                if not isValid(old):
                    continue
                if isinstance(old, QQuickWindow):
                    old.hide()
                elif isinstance(old, QQuickItem):
                    old.setVisible(False)
                    old.setParentItem(None)
                old.deleteLater()
            except RuntimeError:
                pass
        self.mounted.clear()

    def show_window(self, win) -> None:
        """把視窗準備好(無邊框、不在工作列、先放在螢幕外),交給 Argus 嵌進去。"""
        from PySide6.QtCore import Qt

        win.setFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        try:
            from PySide6.QtCore import QSize

            win.setMinimumSize(QSize(1, 1))                          # 主畫面常常設了最小尺寸:嵌進去時要能縮
        except Exception:  # noqa: BLE001
            pass
        win.installEventFilter(self.watch)
        self.boxes_for(win)
        if not win.isVisible():
            win.resize(max(400, win.width()), max(300, win.height()))
            win.setPosition(-32000, -32000)
            win.show()
        self.cur["window"] = win

    def _create(self, file: str):
        """載入 QML 檔、建出畫面物件。回傳 (物件, 元件, 錯誤訊息);失敗時物件是 None。"""
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickItem, QQuickWindow

        component = QQmlComponent(self.engine, QUrl.fromLocalFile(file))
        while component.isLoading():
            self.app.processEvents()
        if component.isError():
            return None, component, _errors(component)
        root_obj = component.createWithInitialProperties({"visible": False})   # 主畫面常常是 Window:先不要讓它自己跳出來
        self.state["owners"][-1].append(component)                 # 元件本身也要留著,建出來的畫面才不會跟著被收掉
        if root_obj is None:
            return None, component, _errors(component)
        QQmlEngine.setObjectOwnership(root_obj, QQmlEngine.ObjectOwnership.CppOwnership)   # 不要被 QML 的垃圾回收收走
        if not isinstance(root_obj, QQuickWindow) and root_obj.inherits("QQuickWindow"):
            # ApplicationWindow 在 Python 這邊只看得到 QWindow:換成 QQuickWindow 才拿得到內容與截圖
            import shiboken6

            owner = root_obj                                      # 原本的包裝擁有這個物件:要留著,不然一被回收視窗就被刪掉
            root_obj = shiboken6.wrapInstance(shiboken6.getCppPointer(owner)[0], QQuickWindow)
            self.state["owners"][-1].append(owner)
        if not (isinstance(root_obj, (QQuickWindow, QQuickItem)) or root_obj.inherits("QQuickPopup")):
            root_obj.deleteLater()                                # 不是畫面:舊的畫面要留著,不能先清掉
            return None, component, "這個檔案不是畫面(不是 Item、視窗或對話框)。"
        return root_obj, component, ""

    def _show(self, root_obj, component):
        """把建好的畫面放上去(視窗用自己的,Item 與對話框放進我們的視窗);回傳實際顯示的物件。"""
        from PySide6.QtCore import QMetaObject
        from PySide6.QtQml import QQmlEngine
        from PySide6.QtQuick import QQuickItem, QQuickWindow

        if isinstance(root_obj, QQuickWindow):
            self.show_window(root_obj)
            return root_obj
        if isinstance(root_obj, QQuickItem):
            root_obj.setParentItem(self.stage)
            root_obj.setVisible(True)
            self.show_window(self.host)
            return root_obj
        root_obj.deleteLater()                                    # 對話框:不能先設成看不見,重新建一個再打開
        root_obj = component.create()
        QQmlEngine.setObjectOwnership(root_obj, QQmlEngine.ObjectOwnership.CppOwnership)
        root_obj.setProperty("parent", self.stage)
        root_obj.setProperty("closePolicy", 0)
        root_obj.setProperty("modal", False)
        QMetaObject.invokeMethod(root_obj, "open")
        self.show_window(self.host)
        return root_obj

    def mount(self, file: str) -> str:
        """把一個 QML 畫面拿出來顯示;回傳錯誤訊息(成功是空字串)。"""
        from PySide6.QtCore import QTimer

        self.state["owners"] = self.state["owners"][-2:] + [[]]
        root_obj, component, problem = self._create(file)
        if problem:
            return problem
        before = self.cur["window"]
        self.clear_mounted()
        root_obj = self._show(root_obj, component)
        self.mounted.append(root_obj)
        self.cur["root"] = root_obj
        # 不再用的視窗的框不留(框跟著那個視窗一起不見)
        self.state["boxes"] = {win: pair for win, pair in self.state["boxes"].items()
                               if win is self.host or win is self.cur["window"]}
        self.fit_stage()
        if before is not None and before is not self.cur["window"]:   # 換了視窗:告訴 Argus 嵌新的那一個
            QTimer.singleShot(200, self.announce)
        return ""

    def announce(self) -> None:
        win = self.cur["window"]
        _say("READY", int(win.winId()), int(win.width()), int(win.height()))

    def marked_at(self, pos):
        win = self.cur["window"]
        return _search(win.contentItem(), pos, self.all_boxes()) if win is not None else None

    def place(self, box, item, label: str) -> None:
        from PySide6.QtCore import QRectF

        win = self.cur["window"]
        if item is None or not item.isVisible() or win is None:
            box.setProperty("visible", False)
            return
        rect = item.mapRectToItem(win.contentItem(), QRectF(0, 0, item.width(), item.height()))
        box.setX(rect.x())
        box.setY(rect.y())
        box.setWidth(rect.width())
        box.setHeight(rect.height())
        box.setProperty("label", label)
        box.setProperty("visible", True)

    def find(self, ident: str):
        win = self.cur["window"]
        if win is None:
            return None
        stack = [win.contentItem()]
        while stack:
            node = stack.pop()
            if node.property(MARK) == ident and node.isVisible():
                return node
            stack.extend(node.childItems())
        return None

    def refresh_chosen(self) -> None:
        win = self.cur["window"]
        if win is None:
            return
        _hover, chosen_box = self.boxes_for(win)
        self.place(chosen_box, self.find(self.state["chosen"]) if self.state["chosen"] else None, "")

    def on_event(self, obj, event) -> bool:
        """畫面視窗的事件:滑鼠移動時框出指著的按鈕,按下時告訴 Argus,離開時拿掉框。事件照常往下傳。"""
        from PySide6.QtCore import QEvent, Qt, QTimer

        if obj is not self.cur["window"]:
            return False
        kind = event.type()
        hover_box, _chosen = self.boxes_for(obj)
        if kind == QEvent.Type.MouseMove:
            item = self.marked_at(event.position())
            if item is not self.state["hover"]:
                self.state["hover"] = item
                self.place(hover_box, item, _label_of(item) if item is not None else "")
        elif kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            item = self.marked_at(event.position())
            if item is not None:
                _say("CLICK", item.property(MARK))
            QTimer.singleShot(450, self.refresh_chosen)             # 按下去可能換了分頁或打開了對話框
        elif kind == QEvent.Type.Leave:
            self.state["hover"] = None
            hover_box.setProperty("visible", False)
        return False

    def on_line(self, text: str) -> None:
        """Argus 傳來的一行指令(見檔案開頭的說明)。"""
        text = text.strip()
        if text == "quit":
            self.app.quit()
            return
        command, sep, arg = text.partition(" ")
        handler = {"select": self._select, "probe": self._probe, "find": self._locate, "open": self._open,
                   "size": self._size, "shot": self._shot}.get(command)
        if sep and handler is not None:
            handler(arg.strip())

    def _select(self, arg: str) -> None:
        self.state["chosen"] = arg
        self.refresh_chosen()

    def _probe(self, arg: str) -> None:                           # 測試用:這個位置(視窗座標)是哪一顆按鈕
        from PySide6.QtCore import QPointF

        x, y = (float(v) for v in arg.split()[0:2])
        item = self.marked_at(QPointF(x, y))
        _say("HIT", item.property(MARK) if item is not None else "-")

    def _locate(self, arg: str) -> None:                          # 測試用:這顆按鈕在視窗的哪裡
        from PySide6.QtCore import QRectF

        item = self.find(arg)
        if item is None:
            _say("AT", "-")
            return
        rect = item.mapRectToItem(self.cur["window"].contentItem(), QRectF(0, 0, item.width(), item.height()))
        _say("AT", round(rect.center().x(), 1), round(rect.center().y(), 1))

    def _open(self, arg: str) -> None:                            # 換到另一個畫面(不用重開行程)
        from PySide6.QtCore import QTimer

        rel = arg                                                 # 專案裡的路徑:換成複本裡的路徑
        prefix = self.job.get("prefix", ".")
        if prefix not in ("", ".") and rel.startswith(prefix + "/"):
            rel = rel[len(prefix) + 1:]
        target = Path(self.job["copy"]) / rel
        problem = self.mount(str(target)) if target.is_file() else "找不到這個畫面的檔案,可以重新檢測一次,讓畫面清單更新。"
        if problem:
            _say("OPENFAIL", problem)
            return
        self.state["hover"] = None
        QTimer.singleShot(300, self.refresh_chosen)
        _say("OPENED", arg)

    def _size(self, arg: str) -> None:
        w, h = (int(v) for v in arg.split()[0:2])
        self.cur["window"].resize(w, h)

    def _shot(self, arg: str) -> None:                            # 測試用:存一張目前的畫面
        self.cur["window"].grabWindow().save(arg)
        _say("SHOT")


def _child(job_path: str) -> int:
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    if job.get("conf"):
        os.environ["QT_QUICK_CONTROLS_CONF"] = job["conf"]
    os.environ.setdefault("QSG_RENDER_LOOP", "basic")           # 嵌在別的視窗裡:畫面在主執行緒畫,比較穩
    import threading

    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication([sys.argv[0]])
    live = _Live(app, job, job_path)
    problem = live.mount(job["file"])
    if problem:
        _say("FAIL", problem)
        return 1

    class Inbox(QObject):
        line = Signal(str)

    inbox = Inbox()
    inbox.line.connect(live.on_line)

    def read_stdin() -> None:
        for raw in sys.stdin:
            inbox.line.emit(raw)
        inbox.line.emit("quit")                                   # Argus 結束了:跟著結束

    threading.Thread(target=read_stdin, daemon=True).start()
    timer = QTimer()
    timer.setInterval(800)
    timer.timeout.connect(live.refresh_chosen)                    # 版面會動(動畫、捲動):框跟著
    timer.start()
    QTimer.singleShot(300, live.announce)
    keep_alive = (live, inbox, timer)  # noqa: F841 - 不要被回收
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(_child(sys.argv[1]))
