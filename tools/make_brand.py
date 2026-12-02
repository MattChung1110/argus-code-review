"""算出圖示與啟動畫面。圖是用真正的 3D 場景(tools/brand_scene.qml)算出來的,不是畫的:

    python tools/make_brand.py

場景裡的金屬、發光、景深、霧都是照物理算的。改設計就改 brand_scene.qml,再重跑這個檔案。
輸出到 ui/CodeReviewContent/images/:
  splash/f_000.jpg … f_179.jpg   啟動畫面的動畫,180 格,30 格一秒,頭尾接得起來(6 秒一圈)
  splash.png                     第一格,動畫讀不到時用
  app_icon.png(1024)、app_icon.ico(16 到 256)

算圖要開一個視窗(Qt Quick 3D 要有真的繪圖環境),大約一分鐘。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtQuick import QQuickView

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "ui" / "CodeReviewContent" / "images"
FRAMES = 180
SPLASH_SIZE = (880, 495)          # 邏輯像素;實際算出來的大小還要乘上螢幕的縮放比例


def _save(image, path, *args) -> None:
    """存一張圖。QImage.save 失敗只回傳 False,不會丟例外;這裡失敗就停下來,不讓指令稿帶著缺的檔案繼續跑。"""
    if image.isNull() or not image.save(str(path), *args):
        raise SystemExit(f"寫入失敗:{path}(影像是空的、沒有對應格式的外掛、磁碟滿了或沒有權限)")


def pump(app: QGuiApplication, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.004)


def open_scene(app: QGuiApplication, mode: str, width: int, height: int) -> QQuickView:
    view = QQuickView()
    view.setFlags(Qt.FramelessWindowHint)
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(str(HERE / "brand_scene.qml")))
    problems = [error.toString() for error in view.errors()]
    if problems or view.rootObject() is None:
        raise SystemExit("場景載入失敗:\n" + "\n".join(problems))
    view.rootObject().setProperty("mode", mode)
    view.resize(width, height)
    view.show()
    pump(app, 2.0)                                # 等第一格和材質都準備好
    return view


def render_splash(app: QGuiApplication) -> None:
    folder = OUT / "splash"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("f_*.jpg"):
        old.unlink()
    view = open_scene(app, "splash", *SPLASH_SIZE)
    frame = QImage()
    for index in range(FRAMES):
        view.rootObject().setProperty("t", index / FRAMES)
        pump(app, 0.06)
        frame = view.grabWindow()
        _save(frame, folder / f"f_{index:03d}.jpg", "JPG", 94)
        if index == 0:
            _save(frame, OUT / "splash.png")
    view.close()
    print("splash", FRAMES, "frames", frame.width(), "x", frame.height())


def tile(render: QImage, size: int) -> QImage:
    """把算好的圖裁成圓角方塊,加一圈很細的亮邊。"""
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    radius = size * 0.225
    shape = QPainterPath()
    shape.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    p.setClipPath(shape)
    p.drawImage(QRectF(0, 0, size, size), render)
    shade = QLinearGradient(0, 0, 0, size)             # 上下各壓暗一點,主體更集中
    shade.setColorAt(0, QColor(0, 0, 0, 70))
    shade.setColorAt(0.35, QColor(0, 0, 0, 0))
    shade.setColorAt(0.75, QColor(0, 0, 0, 0))
    shade.setColorAt(1, QColor(0, 0, 0, 90))
    p.fillRect(0, 0, size, size, QBrush(shade))
    p.setClipping(False)
    if size >= 64:
        p.setPen(QPen(QColor(150, 190, 255, 60), max(1.0, size * 0.006)))
        p.setBrush(Qt.NoBrush)
        inset = size * 0.004
        p.drawRoundedRect(QRectF(inset, inset, size - 2 * inset, size - 2 * inset), radius, radius)
    p.end()
    return image


def render_icon(app: QGuiApplication) -> None:
    scale = app.primaryScreen().devicePixelRatio() if app.primaryScreen() else 1.0
    side = round(1024 / scale)
    view = open_scene(app, "icon", side, side)
    view.rootObject().setProperty("t", 0.12)
    pump(app, 0.6)
    render = view.grabWindow().scaled(1024, 1024, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    view.close()
    _save(tile(render, 1024), OUT / "app_icon.png")
    try:
        from PIL import Image

        sizes = [16, 24, 32, 48, 64, 128, 256]
        frames = []
        for size in sizes:
            # 小尺寸把主體放大一點再裁:16 像素時整個場景縮下去會糊成一團
            zoom = 1.0 if size >= 64 else 1.3
            crop = int(1024 / zoom)
            offset = (1024 - crop) // 2
            source = render.copy(offset, offset, crop, crop)
            path = OUT / f"_icon_{size}.png"
            _save(tile(source.scaled(size * 4, size * 4, Qt.IgnoreAspectRatio, Qt.SmoothTransformation), size * 4)
                  .scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation), path)
            frames.append(Image.open(path).copy())
            path.unlink()
        frames[-1].save(OUT / "app_icon.ico", format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[:-1])
    except ImportError:
        _save(tile(render, 256), OUT / "app_icon.ico")
    print("icon ok")


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    OUT.mkdir(parents=True, exist_ok=True)
    render_splash(app)
    render_icon(app)
    print("ok", OUT)


if __name__ == "__main__":
    main()
