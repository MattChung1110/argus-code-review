import QtQuick
import QtQuick3D
import QtQuick3D.Helpers

// 設計工具與 QML 測試用的替身:真正的程式用 Python 的 CellMesh(src/codereview/desktop/cellmesh.py)。
// cells:[x, y, z, e, ...],每四個數字是一個函式節點(中心與半徑),畫成一個八面體
ProceduralMesh {
    property var cells: []
    readonly property int vertexCount: positions.length
    primitiveMode: ProceduralMesh.Triangles
    positions: {
        var out = []
        for (var k = 0; k + 3 < cells.length; k += 4) {
            var x = cells[k], y = cells[k + 1], z = cells[k + 2], e = cells[k + 3]
            var px = Qt.vector3d(x + e, y, z), nx = Qt.vector3d(x - e, y, z)
            var py = Qt.vector3d(x, y + e, z), ny = Qt.vector3d(x, y - e, z)
            var pz = Qt.vector3d(x, y, z + e), nz = Qt.vector3d(x, y, z - e)
            out.push(py, px, pz, py, pz, nx, py, nx, nz, py, nz, px, ny, pz, px, ny, nx, pz, ny, nz, nx, ny, px, nz)
        }
        return out
    }
}
