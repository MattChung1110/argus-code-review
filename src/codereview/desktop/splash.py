"""啟動畫面:主視窗出現之前先顯示,讓人知道程式正在開、開到哪裡。

畫面是事先用真正的 3D 場景算好的 180 格動畫(tools/make_brand.py 用 tools/brand_scene.qml 算出來,
放在 ui/CodeReviewContent/images/splash/),這裡一格一格播。事先算好的好處:材質與光是照物理算的,
啟動時不用等 3D 引擎準備好,而且任何顯示卡都能播。動畫讀不到時用第一格(splash.png),再沒有就用純色。

進度是真的:每完成一個啟動步驟(載入檢測引擎、開啟資料庫、整理舊紀錄、建立介面)才往前走。

水晶像在充能:播放的速度跟著進度走,剛開始慢慢轉,越接近完成轉得越快;同時光點從四周被吸進去、
外面一圈能量環跟著進度補滿、後面的光越來越亮,到 100% 時閃一下放出一圈光。

啟動畫面在「另一個行程」裡跑(start() 開的),主程式只透過管線告訴它進度。原因:主程式載入檢測引擎與建立
介面時,Python 一次只能做一件事,同一個行程裡的動畫一定會一頓一頓的。分開之後動畫一直是順的。
另一個行程開不起來時,才退回在主程式裡顯示(會卡,但至少看得到進度)。
"""
from __future__ import annotations

import math
import random
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QApplication, QWidget

from codereview.desktop import fonts

# 打包後(PyInstaller)介面檔在 _internal 底下的 ui(sys._MEIPASS);從原始碼執行時在專案的 ui 資料夾。
# 以前一律用原始碼的相對位置,打包版找不到動畫的圖,只剩背景(水晶不見)
_BASE = Path(sys._MEIPASS) if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS") else Path(__file__).resolve().parents[3]
IMAGES = _BASE / "ui" / "CodeReviewContent" / "images"
WIDTH, HEIGHT = 880, 495
FPS = 30                      # 動畫是 30 格一秒算出來的,180 格一圈(6 秒)
SLOWEST, FASTEST = 0.45, 3.4  # 充能:進度 0 時用 0.45 倍的速度播,100% 時 3.4 倍
CORE = (WIDTH * 0.285, HEIGHT * 0.5)      # 水晶在畫面上的位置(和 tools/brand_scene.qml 的 splash 模式一致)


def charge_speed(progress: float) -> float:
    """進度(0 到 1)對應的播放倍數。前半段變化小,後半段加速得快,看起來像蓄力之後衝刺。"""
    progress = min(1.0, max(0.0, progress))
    return SLOWEST + (FASTEST - SLOWEST) * progress ** 1.7


def assets_ok() -> bool:
    """啟動畫面的圖(背景與水晶動畫)找得到嗎(冒煙測試用)。"""
    return (IMAGES / "splash.png").is_file() and len(list((IMAGES / "splash").glob("f_*.jpg"))) > 10


class Splash(QWidget):
    def __init__(self, version: str = ""):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setFixedSize(WIDTH, HEIGHT)
        self._art = QPixmap(str(IMAGES / "splash.png"))
        self._frame_paths = sorted((IMAGES / "splash").glob("f_*.jpg"))
        self._frames: dict[int, QImage] = {}
        self._backdrop_cache: QPixmap | None = None
        # 星點:位置固定(同一個種子),每一顆有自己的大小、飄動速度與閃爍的相位
        seed = random.Random(7)
        self._stars = [(seed.random(), seed.random(), 0.6 + seed.random() * 1.6, 0.004 + seed.random() * 0.012, seed.random() * 6.28)
                       for _ in range(110)]
        # 所有的格子在背景先解碼好(QImage 可以在別的執行緒讀);畫的時候直接拿,不會因為讀檔卡一下
        threading.Thread(target=self._preload, daemon=True).start()
        self._version = version
        self._fraction = 0.0
        self._shown = 0.0                       # 畫面上的進度:慢慢追上真正的進度,不會一格一格跳
        self._text = "準備啟動"
        self._started = time.monotonic()
        self._last_tick = self._started
        self._position = 0.0                    # 播到第幾格(帶小數);每一次重畫依現在的速度往前走
        self._energy = 0.0                      # 光點往裡流的進度;同樣跟著速度走
        self._full_at = 0.0                     # 充到 100% 的時間(放出那一圈光用);0 表示還沒
        sparks = random.Random(11)
        # 被吸進去的光點:各自的方向、起點的遠近、大小、在一輪裡的先後
        self._sparks = [(sparks.random() * math.tau, 0.75 + sparks.random() * 0.5, 0.8 + sparks.random() * 1.6, sparks.random())
                        for _ in range(46)]
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)   # 預設的計時器在 Windows 上有十幾毫秒的誤差,動畫會忽快忽慢
        self._timer.setInterval(16)            # 每秒重畫 60 次:進度條與光點滑得順,動畫本身照 30 格一秒換
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.center().x() - WIDTH // 2, area.center().y() - HEIGHT // 2)

    def _log_paint(self) -> None:
        """量測用:設定 ARGUS_SPLASH_LOG 時,記下每一次重畫的時間(看動畫有沒有卡)。"""
        target = os.environ.get("ARGUS_SPLASH_LOG")
        if target:
            with open(target, "a", encoding="utf-8") as handle:
                handle.write(f"{time.monotonic():.4f}\n")

    def _tick(self) -> None:
        now = time.monotonic()
        elapsed = min(0.1, now - self._last_tick)          # 視窗被卡住之後不要一次跳一大段
        self._last_tick = now
        self._shown += (self._fraction - self._shown) * 0.18
        speed = charge_speed(self._shown)
        self._position += elapsed * FPS * speed
        self._energy += elapsed * (0.25 + 0.5 * speed)
        if self._shown >= 0.995 and not self._full_at:
            self._full_at = now
        self.update()

    def _preload(self) -> None:
        for index, path in enumerate(self._frame_paths):
            image = QImage(str(path))
            if not image.isNull():
                self._frames[index] = image.convertToFormat(QImage.Format_RGB32)

    def _frame(self):
        """現在該播哪一格。還沒解碼好的那一格,先用最近一格已經好的頂著。"""
        if not self._frame_paths:
            return self._art
        index = int(self._position) % len(self._frame_paths)
        for back in range(len(self._frame_paths)):
            image = self._frames.get((index - back) % len(self._frame_paths))
            if image is not None:
                return image
        return self._art

    def _next_frame(self):
        """下一格與混合的比例(0 到 1)。動畫是 30 格一秒算的,螢幕一秒畫 60 次;慢速播放時同一格會停好幾次,
        看起來一頓一頓。把相鄰兩格依時間的小數部分混在一起,任何速度都是連續的。下一格還沒解碼好就不混。"""
        if not self._frame_paths:
            return None, 0.0
        count = len(self._frame_paths)
        image = self._frames.get((int(self._position) + 1) % count)
        if image is None or self._frames.get(int(self._position) % count) is None:
            return None, 0.0
        return image, self._position - int(self._position)

    def step(self, fraction: float, text: str, pump: bool = True) -> None:
        """走到第幾成、正在做什麼。pump:同一個行程裡顯示時,要自己處理一次畫面事件,文字才會馬上出現。"""
        self._fraction = max(self._fraction, min(1.0, fraction))
        self._text = text
        if pump:
            self.repaint()
            QApplication.processEvents()

    def run_in_background(self, work) -> None:
        """把花時間的工作放到另一個執行緒,這裡繼續處理畫面,所以圖形會一直轉。工作丟出的例外會在這裡重新丟出。"""
        box: dict = {}

        def runner() -> None:
            try:
                work()
            except BaseException as exc:  # noqa: BLE001 - 要帶回主執行緒
                box["error"] = exc

        thread = threading.Thread(target=runner, daemon=True)
        thread.start()
        while thread.is_alive():
            QApplication.processEvents()
            thread.join(0.012)
        if "error" in box:
            raise box["error"]

    def _backdrop(self) -> QPixmap:
        """不會動的背景,畫一次存起來:深色的底、兩團星雲的光、往遠處收斂的直線。"""
        if self._backdrop_cache is not None:
            return self._backdrop_cache
        image = QPixmap(WIDTH, HEIGHT)
        image.fill(QColor("#03050B"))
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        for cx, cy, radius, color in ((WIDTH * 0.24, HEIGHT * 0.42, WIDTH * 0.46, QColor(38, 150, 190, 70)),
                                      (WIDTH * 0.80, HEIGHT * 0.12, WIDTH * 0.42, QColor(110, 80, 220, 46)),
                                      (WIDTH * 0.62, HEIGHT * 1.02, WIDTH * 0.50, QColor(20, 110, 160, 54))):
            glow = QRadialGradient(cx, cy, radius)
            glow.setColorAt(0, color)
            glow.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
            p.fillRect(image.rect(), QBrush(glow))
        horizon = HEIGHT * 0.62
        vanish = WIDTH * 0.30
        for k in range(-14, 22):                                   # 地面的直線:往遠處的一個點收斂
            x_far = vanish + k * 26
            x_near = vanish + k * 150
            fade = QLinearGradient(0, horizon, 0, HEIGHT)
            fade.setColorAt(0, QColor(79, 216, 235, 0))
            fade.setColorAt(1, QColor(79, 216, 235, 38))
            p.setPen(QPen(QBrush(fade), 1))
            p.drawLine(QPointF(x_far, horizon), QPointF(x_near, HEIGHT))
        p.end()
        self._backdrop_cache = image
        return image

    def _paint_motion(self, p: QPainter, seconds: float) -> None:
        """會動的部分:往前流動的橫線、慢慢飄的星點、一道掃過的光。"""
        horizon = HEIGHT * 0.62
        phase = (seconds * 0.22) % 1.0
        for k in range(9):                                          # 地面的橫線:越近越疏,一直往前流
            depth = ((k + phase) / 9) ** 2.2
            y = horizon + (HEIGHT - horizon) * depth
            p.setPen(QPen(QColor(79, 216, 235, int(8 + 40 * depth)), 1))
            p.drawLine(QPointF(0, y), QPointF(WIDTH, y))
        p.setPen(Qt.NoPen)
        for x, y, size, speed, twinkle in self._stars:              # 星點:往左慢慢飄,各自閃爍
            px = ((x - seconds * speed) % 1.0) * WIDTH
            py = y * horizon * 1.05
            alpha = int(70 + 110 * (0.5 + 0.5 * math.sin(seconds * 1.6 + twinkle)))
            p.setBrush(QColor(170, 225, 255, alpha))
            p.drawEllipse(QPointF(px, py), size * 0.55, size * 0.55)
        sweep_x = ((seconds * 0.11) % 1.4 - 0.2) * WIDTH            # 一道斜的光慢慢掃過
        beam = QLinearGradient(sweep_x - 120, 0, sweep_x + 120, HEIGHT * 0.5)
        beam.setColorAt(0, QColor(139, 233, 245, 0))
        beam.setColorAt(0.5, QColor(139, 233, 245, 16))
        beam.setColorAt(1, QColor(139, 233, 245, 0))
        p.fillRect(self.rect(), QBrush(beam))

    def _paint_charge(self, p: QPainter, now: float) -> None:
        """充能的效果,疊在水晶上:後面的光、被吸進去的光點、一圈能量環、充滿時放出的一圈光。"""
        charge = min(1.0, max(0.0, self._shown))
        cx, cy = CORE
        reach = HEIGHT * 0.46
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        # 後面的光:越充越亮,還會跟著一下一下地脈動,越接近充滿跳得越快
        beat = 0.5 + 0.5 * math.sin(self._energy * 5.0)
        glow = QRadialGradient(cx, cy, reach * (0.55 + 0.35 * charge + 0.06 * beat))
        glow.setColorAt(0, QColor(120, 225, 255, int(10 + 95 * charge + 30 * charge * beat)))
        glow.setColorAt(0.45, QColor(70, 150, 255, int(4 + 38 * charge)))
        glow.setColorAt(1, QColor(40, 90, 220, 0))
        p.fillRect(self.rect(), QBrush(glow))
        # 光點:從四周沿著稍微彎的路線被吸向中心,越靠近越亮、越小
        p.setPen(Qt.NoPen)
        for angle, far, size, offset in self._sparks:
            travel = (self._energy * 0.5 + offset) % 1.0              # 0 在外面,1 到中心
            distance = reach * far * (1.0 - travel) ** 1.35
            bend = angle + 1.4 * travel                                # 一邊往裡一邊繞
            alpha = int(255 * min(1.0, travel * 3.0) * (0.25 + 0.75 * charge) * (1.0 - travel * 0.25))
            if alpha <= 3:
                continue
            p.setBrush(QColor(150, 235, 255, min(255, alpha)))
            radius = size * (1.25 - 0.7 * travel)
            p.drawEllipse(QPointF(cx + distance * math.cos(bend), cy + distance * math.sin(bend) * 0.82), radius, radius)
        # 能量環:從正上方順時針補滿,補到哪裡就是載入到哪裡
        ring = QRectF(cx - reach * 0.78, cy - reach * 0.78, reach * 1.56, reach * 1.56)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(120, 200, 255, 26), 1.2))
        p.drawEllipse(ring)
        pen = QPen(QColor(110, 232, 250, int(120 + 110 * charge)), 2.4)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(ring, 90 * 16, -int(360 * 16 * charge))
        head = math.radians(90 - 360 * charge)                          # 環的前端一個亮點
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(200, 248, 255, 230))
        p.drawEllipse(QPointF(cx + ring.width() / 2 * math.cos(head), cy - ring.height() / 2 * math.sin(head)), 3.2, 3.2)
        # 充滿:一圈光往外放出去,同時整顆閃一下
        if self._full_at:
            age = (now - self._full_at) / 0.55
            if age < 1.0:
                wave = reach * (0.3 + 1.5 * age)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(210, 250, 255, int(230 * (1.0 - age))), 3.0 * (1.0 - age) + 0.6))
                p.drawEllipse(QPointF(cx, cy), wave, wave)
                flash = QRadialGradient(cx, cy, reach * 0.9)
                flash.setColorAt(0, QColor(235, 252, 255, int(170 * (1.0 - age) ** 2)))
                flash.setColorAt(1, QColor(120, 220, 255, 0))
                p.fillRect(self.rect(), QBrush(flash))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt 的命名
        from codereview import APP_NAME, APP_SUBTITLE, APP_TAGLINE

        self._log_paint()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        frame = self._frame()
        p.drawPixmap(0, 0, self._backdrop())
        self._paint_motion(p, time.monotonic() - self._started)
        # 晶體的動畫是黑底的:用「濾色」疊上去,黑的地方透出背景,亮的地方照樣亮
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        if frame.isNull():
            pass
        elif isinstance(frame, QImage):
            following, mix = self._next_frame()
            if following is None or mix < 0.02:
                p.drawImage(self.rect(), frame)
            else:
                p.setOpacity(1.0 - mix)
                p.drawImage(self.rect(), frame)
                p.setOpacity(mix)
                p.drawImage(self.rect(), following)
                p.setOpacity(1.0)
        else:
            p.drawPixmap(self.rect(), frame)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        self._paint_charge(p, time.monotonic())
        veil = QLinearGradient(WIDTH * 0.46, 0, WIDTH * 0.80, 0)          # 右邊壓暗,文字才讀得清楚
        veil.setColorAt(0, QColor(2, 4, 10, 0))
        veil.setColorAt(1, QColor(2, 4, 10, 175))
        p.fillRect(self.rect(), QBrush(veil))
        left, right = int(WIDTH * 0.54), WIDTH - 48
        title = QFont(fonts.family("number"), 46, QFont.DemiBold)
        title.setLetterSpacing(QFont.AbsoluteSpacing, 10)
        p.setFont(title)
        p.setPen(QColor("#F3F4F6"))
        p.drawText(left, 196, APP_NAME.upper())
        sub = QFont(fonts.family("number"), 12, QFont.DemiBold)
        sub.setLetterSpacing(QFont.AbsoluteSpacing, 4)
        p.setFont(sub)
        p.setPen(QColor("#5BE3F5"))
        p.drawText(left + 3, 232, APP_SUBTITLE)
        rule = QLinearGradient(left, 0, left + 240, 0)
        rule.setColorAt(0, QColor("#5BE3F5"))
        rule.setColorAt(1, QColor(138, 99, 255, 0))
        p.fillRect(QRectF(left + 3, 250, 240, 2), QBrush(rule))
        p.setPen(QColor("#A7ADB6"))
        p.setFont(QFont(fonts.family("text"), 10))
        p.drawText(left + 3, 282, APP_TAGLINE)
        p.setPen(QColor("#6E7580"))
        p.setFont(QFont(fonts.family("number"), 9))
        p.drawText(left + 3, 306, "VERSION " + self._version)
        # 進度條
        bar = QRectF(left, HEIGHT - 110, right - left, 6)
        track = QPainterPath()
        track.addRoundedRect(bar, 3, 3)
        p.fillPath(track, QColor(255, 255, 255, 26))
        filled = QRectF(bar.x(), bar.y(), max(6.0, bar.width() * self._shown), bar.height())
        glow = QLinearGradient(filled.left(), 0, filled.right(), 0)
        glow.setColorAt(0, QColor("#2F7BFF"))
        glow.setColorAt(1, QColor("#5BE3F5"))
        done = QPainterPath()
        done.addRoundedRect(filled, 3, 3)
        p.fillPath(done, QBrush(glow))
        halo = QRectF(filled.right() - 26, filled.y() - 5, 32, 16)        # 進度條前端的一點光
        shine = QLinearGradient(halo.left(), 0, halo.right(), 0)
        shine.setColorAt(0, QColor(91, 227, 245, 0))
        shine.setColorAt(0.8, QColor(91, 227, 245, 90))
        shine.setColorAt(1, QColor(91, 227, 245, 0))
        p.fillRect(halo, QBrush(shine))
        p.setPen(QColor("#D5DAE1"))
        p.setFont(QFont(fonts.family("text"), 10))
        p.drawText(QRectF(left, HEIGHT - 94, right - left - 60, 24), Qt.AlignLeft | Qt.AlignVCenter, self._text)
        p.setPen(QColor("#5BE3F5"))
        p.setFont(QFont(fonts.family("number"), 11))
        p.drawText(QRectF(right - 60, HEIGHT - 94, 60, 24), Qt.AlignRight | Qt.AlignVCenter, f"{round(self._shown * 100)}%")
        p.end()


# ---------------------------------------------------------------- 在另一個行程裡跑
class RemoteSplash:
    """主程式這邊的遙控器:把進度寫進管線,另一個行程裡的啟動畫面照著畫。"""

    def __init__(self, process: subprocess.Popen):
        self._process = process

    def _send(self, line: str) -> None:
        try:
            self._process.stdin.write(line.replace("\n", " ") + "\n")
            self._process.stdin.flush()
        except (OSError, ValueError):
            pass                                   # 啟動畫面自己先關掉了,不影響主程式

    def show(self) -> None:
        pass

    def step(self, fraction: float, text: str) -> None:
        self._send(f"step|{fraction:.3f}|{text}")

    def run_in_background(self, work) -> None:
        work()                                     # 動畫在別的行程,這裡直接做就好

    def close(self) -> None:
        self._send("quit")
        try:
            self._process.stdin.close()
        except (OSError, ValueError):
            pass


def start(version: str):
    """開啟動畫面。優先開在另一個行程;開不起來就在這個行程裡顯示。"""
    if getattr(sys, "frozen", False):
        command = [sys.executable, "--argus-splash", version]
    else:
        command = [sys.executable, "-m", "codereview.desktop.splash", version]
    env = dict(os.environ)
    source = str(Path(__file__).resolve().parents[2])
    env["PYTHONPATH"] = source + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, text=True, encoding="utf-8", env=env,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return RemoteSplash(process)
    except OSError:
        splash = Splash(version)
        splash.show()
        return splash


class _Bridge(QObject):
    received = Signal(str)


def serve(version: str) -> int:
    """另一個行程的進入點:顯示啟動畫面,從標準輸入讀進度,讀到 quit 或主程式結束就關掉。"""
    app = QApplication.instance() or QApplication(sys.argv[:1])
    fonts.install_fallbacks()                     # Linux 沒裝 Noto Sans CJK TC 時,換成裝了的中文字型
    splash = Splash(version)
    splash.show()
    bridge = _Bridge()

    def handle(line: str) -> None:
        if line.startswith("step|"):
            _kind, fraction, text = (line.split("|", 2) + ["", ""])[:3]
            try:
                splash.step(float(fraction), text, pump=False)
            except ValueError:
                pass
        elif line in ("quit", ""):
            splash.close()
            app.quit()

    bridge.received.connect(handle)

    echo = os.environ.get("ARGUS_SPLASH_ECHO")       # 冒煙測試:把收到的文字寫到這個檔案,確認沒有變成亂碼

    def read() -> None:
        # 主程式用 UTF-8 寫;一定要用 UTF-8 讀。打包版的 sys.stdin 用系統的編碼(繁中 Windows 是 Big5),中文會變亂碼
        stream = sys.stdin.buffer if sys.stdin is not None else os.fdopen(0, "rb")
        for raw in stream:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if echo:
                with open(echo, "a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            bridge.received.emit(line)
        bridge.received.emit("")                   # 主程式關掉管線(結束或當掉):跟著關

    threading.Thread(target=read, daemon=True).start()
    QTimer.singleShot(60_000, app.quit)            # 保險:最多顯示一分鐘
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(serve(sys.argv[1] if len(sys.argv) > 1 else ""))
