"""算出側欄標誌的動畫(一張拼好的圖):

    python tools/make_mark.py

為什麼:側欄的晶體原本是即時算的 3D,每一格都要主執行緒更新;程式在載入大型專案時主執行緒很忙,晶體就停住了。
現在先把動畫一格一格算好存成一張圖,側欄用著色器在「繪圖執行緒」上播放(UniformAnimator),主執行緒再忙也照樣轉。

做法:tools/MarkScene.qml(和原本側欄同一個場景,放在 mark_frame.qml 的畫框中間,背景透明)設成手動,每一格設定轉了幾度(turn)與時間(sway),
抓下那一格。整段 18 秒(待命時剛好轉一圈),每秒 12 格,共 216 格;最後 2 秒和開頭交疊淡入,接回第一格時看不出跳動。
輸出:ui/CodeReviewContent/images/mark_atlas.png(18 欄 × 12 列,每格 FRAME 像素)。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QSurfaceFormat
from PySide6.QtQuick import QQuickView

HERE = Path(__file__).resolve().parent
UI = HERE.parent / "ui"
OUT = UI / "CodeReviewContent" / "images" / "mark_atlas.png"
FRAME = 128                    # 每一格的像素:晶體佔中間 1/1.6(側欄顯示 40,整格 64,高解析度螢幕也夠清楚)
SECONDS = 18.0                 # 待命時每秒 20 度,18 秒剛好一圈
FPS = 12
COUNT = int(SECONDS * FPS)     # 216
COLS = 18
ROWS = (COUNT + COLS - 1) // COLS
BLEND = 2 * FPS                # 最後 2 秒和開頭交疊
SPEED = 20.0                   # 每秒轉幾度(和 BrandMark 待命時一樣)


def pump(app: QGuiApplication, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.004)


def main() -> None:
    fmt = QSurfaceFormat.defaultFormat()
    fmt.setAlphaBufferSize(8)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QGuiApplication(sys.argv)
    view = QQuickView()
    view.setFlags(Qt.FramelessWindowHint)
    view.setColor(QColor(0, 0, 0, 0))
    view.engine().addImportPath(str(UI))
    view.engine().addImportPath(str(UI / "mock"))
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(str(HERE / "mark_frame.qml")))
    problems = [error.toString() for error in view.errors()]
    if problems or view.rootObject() is None:
        raise SystemExit("場景載入失敗:\n" + "\n".join(problems))
    mark = view.rootObject()
    mark.setProperty("manual", True)
    ratio = view.devicePixelRatio() or 1.0
    view.resize(int(round(FRAME / ratio)), int(round(FRAME / ratio)))
    view.show()
    pump(app, 1.5)
    scene = mark.childItems()[0]
    print("window", view.width(), view.height(), "ratio", ratio, "root", mark.width(), mark.height(),
          "scene", scene.x(), scene.y(), scene.width(), scene.height())

    def grab(t: float) -> QImage:
        mark.setProperty("turn", (t * SPEED) % 360)
        mark.setProperty("sway", t)
        pump(app, 0.05)
        image = view.grabWindow().convertToFormat(QImage.Format_ARGB32_Premultiplied)
        image = image.scaled(FRAME, FRAME, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        image.setDevicePixelRatio(1.0)          # 抓下來的圖帶著螢幕的縮放比例,拼圖時會被縮小、擠到左上角
        return image

    frames = [grab(index / FPS) for index in range(COUNT)]
    # 最後 2 秒:和「開頭之前」的那 2 秒交疊淡入。轉的角度一樣(剛好一圈),只有晃動的時間不同,淡入後接回第一格
    for k in range(BLEND):
        index = COUNT - BLEND + k
        before = grab((index - COUNT) / FPS)
        weight = (k + 1) / (BLEND + 1)
        mixed = QImage(frames[index])
        painter = QPainter(mixed)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.drawImage(0, 0, frames[index])
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        painter.setOpacity(weight)
        painter.drawImage(0, 0, before)
        painter.end()
        frames[index] = mixed
    atlas = QImage(COLS * FRAME, ROWS * FRAME, QImage.Format_ARGB32_Premultiplied)
    atlas.fill(Qt.transparent)
    painter = QPainter(atlas)
    painter.setCompositionMode(QPainter.CompositionMode_Source)
    for index, frame in enumerate(frames):
        painter.drawImage((index % COLS) * FRAME, (index // COLS) * FRAME, frame)
    painter.end()
    if not atlas.save(str(OUT)):
        raise SystemExit(f"寫入失敗:{OUT}")
    view.close()
    print("mark atlas", COUNT, "frames", atlas.width(), "x", atlas.height(), "->", OUT)


if __name__ == "__main__":
    main()
