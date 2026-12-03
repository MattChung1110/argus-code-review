"""網狀圖上「函式與類別」的小八面體,在 Python 這邊組成一個幾何體(第 38 代 R5-1)。

原本 NeuroGraph.qml 在 JavaScript 裡為每個函式節點產生 24 個 Qt.vector3d(八個三角形的頂點),
大型專案(4,200 個函式節點)一次產生十萬個向量物件,再整份轉成 ProceduralMesh 的頂點:
切到 3D、換排法停下來的那一刻畫面停住 0.2 到 0.6 秒,JavaScript 的記憶體也一直留著這十萬個物件。
現在 QML 只給每個函式節點四個數字(中心 x、y、z 與半徑),頂點在這裡用一個陣列組好,直接交給 GPU。
"""
from __future__ import annotations

from array import array
from operator import itemgetter

from PySide6.QtCore import Property, QByteArray, Signal
from PySide6.QtGui import QVector3D
from PySide6.QtQuick3D import QQuick3DGeometry

# 八面體的六個尖端(+x、-x、+y、-y、+z、-z)與 8 個三角形(24 個頂點),和原本 QML 的順序一樣
_PX, _NX, _PY, _NY, _PZ, _NZ = range(6)
OCTAHEDRON = (_PY, _PX, _PZ, _PY, _PZ, _NX, _PY, _NX, _NZ, _PY, _NZ, _PX,
              _NY, _PZ, _PX, _NY, _NX, _PZ, _NY, _NZ, _NX, _NY, _PX, _NZ)
_PICK = itemgetter(*[3 * tip + axis for tip in OCTAHEDRON for axis in range(3)])     # 72 個數字從 18 個裡挑


def octahedra(cells) -> tuple[array, tuple[float, ...]]:
    """cells:[x, y, z, e, x, y, z, e, ...](e 是中心到尖端的距離)。
    回傳 (頂點陣列 float32,每個函式節點 72 個數字;範圍 (minx, miny, minz, maxx, maxy, maxz))。"""
    values = [float(v) for v in cells]
    out = array("f")
    low = [float("inf")] * 3
    high = [float("-inf")] * 3
    for k in range(0, len(values) - 3, 4):
        x, y, z, e = values[k], values[k + 1], values[k + 2], values[k + 3]
        out.extend(_PICK((x + e, y, z, x - e, y, z, x, y + e, z, x, y - e, z, x, y, z + e, x, y, z - e)))
        low = [min(low[0], x - e), min(low[1], y - e), min(low[2], z - e)]
        high = [max(high[0], x + e), max(high[1], y + e), max(high[2], z + e)]
    if not len(out):
        return out, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    return out, (low[0], low[1], low[2], high[0], high[1], high[2])


class CellMesh(QQuick3DGeometry):
    """QML 用法:Model { geometry: CellMesh { cells: [x, y, z, e, ...] } }"""

    cellsChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._cells: list = []
        self._count = 0
        self.setPrimitiveType(QQuick3DGeometry.PrimitiveType.Triangles)
        self.setStride(12)
        self.addAttribute(QQuick3DGeometry.Attribute.Semantic.PositionSemantic, 0,
                          QQuick3DGeometry.Attribute.ComponentType.F32Type)

    def _get_cells(self) -> list:
        return self._cells

    def _set_cells(self, value) -> None:
        cells = list(value or [])
        if cells == self._cells:
            return
        self._cells = cells
        vertices, bounds = octahedra(cells)
        self._count = len(vertices) // 3
        self.setVertexData(QByteArray(vertices.tobytes()))
        self.setBounds(QVector3D(*bounds[:3]), QVector3D(*bounds[3:]))
        self.update()
        self.cellsChanged.emit()

    cells = Property("QVariantList", _get_cells, _set_cells, notify=cellsChanged)
    vertexCount = Property(int, lambda s: s._count, notify=cellsChanged)
