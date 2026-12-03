import QtQuick
import QtQuick3D

// 立體圖裡重複很多次的小東西(光暈、箭頭、流動的光點、外環)用 instancing 一次畫完(第 38 代 R10-1)。
//
// 原本每一個光暈、每一個箭頭都是一個 QML 的 Model(加上它的材質、綁定與動畫):架構圖 220 個有問題的檔案
// 就有好幾百個光暈物件,資料流 259 條線就有 518 個箭頭(各一個 Node 加一個 Model)。切到 3D 的那一刻要一個一個建立,
// 畫面停住;建好之後也一直佔著記憶體。現在同一種東西只有一個 Model,每個實例只是一個很小的 InstanceListEntry
// (只有位置、旋轉、縮放、顏色),數量變少時留著重用。實例表由 Qt 自己(C++)在繪圖時組好。
// (不用 Python 寫的 QQuick3DInstancing:它的 getInstanceBuffer 在繪圖執行緒上呼叫 Python,
//  主執行緒在 Python 裡等繪圖執行緒時(例如截圖 grabWindow)會互相等住,整個程式卡死。)
//
// 用法:Model { source: "#Cone"; instancing: RowInstances { rows: [...] } ; materials: ... }
//
// rows 每 13 個數字一個實例:
//     x, y, z            位置
//     sx, sy, sz         縮放
//     dx, dy, dz         方向:把模型原本朝上(+Y)的那一端轉到這個方向;三個都是 0 時用 facing
//     r, g, b, a         顏色(0 到 1;會和材質的 baseColor 相乘,a 是透明度)
// facing:方向是 0 的實例都轉成這個方向(例如光暈永遠正對鏡頭)。
// tracks 與 t:沿著線流動的光點。tracks 每 13 個數字一條線(見 trackRows),t 是 0 到 1 的共同時間;
//     有 tracks 時 rows 由它算出來。
InstanceList {
    id: list

    readonly property int stride: 13
    property var rows: []
    property quaternion facing: Qt.quaternion(1, 0, 0, 0)
    property var tracks: []
    property real t: 0
    readonly property int count: shown
    property int shown: 0

    hasTransparency: true

    // ---- 沿著線流動的光點 ----
    //   ax, ay, az, bx, by, bz   起點與終點
    //   phase                    錯開的起點(0 到 1)
    //   mode                     0 單向(a 走到 b 再從頭來)、1 雙向(走過去再走回來)、2 單向而且兩端淡出
    //   size                     光點的大小
    //   r, g, b, a               顏色
    function trackRows(list2, time) {
        var out = []
        for (var k = 0; k + 12 < list2.length; k += 13) {
            var p = (time + list2[k + 6]) % 1, mode = list2[k + 7], s = list2[k + 8]
            var u = mode === 1 ? (p < 0.5 ? p * 2 : 2 - p * 2) : p
            var a = mode === 2 ? list2[k + 12] * Math.sin(p * Math.PI) : list2[k + 12]
            out.push(list2[k] + (list2[k + 3] - list2[k]) * u, list2[k + 1] + (list2[k + 4] - list2[k + 1]) * u,
                     list2[k + 2] + (list2[k + 5] - list2[k + 2]) * u, s, s, s, 0, 0, 0,
                     list2[k + 9], list2[k + 10], list2[k + 11], a)
        }
        return out
    }
    // 把 +Y 轉到 (dx, dy, dz) 的四元數
    function upTo(dx, dy, dz) {
        var n = Math.sqrt(dx * dx + dy * dy + dz * dz)
        dx /= n; dy /= n; dz /= n
        if (dy < -0.999999)
            return Qt.quaternion(0, 1, 0, 0)                  // 正好朝下:繞 X 轉半圈
        var w = 1 + dy, m = Math.sqrt(w * w + dz * dz + dx * dx)
        return Qt.quaternion(w / m, dz / m, 0, -dx / m)
    }

    property var pool: []
    property var facingEntries: []            // 用 facing 的實例:鏡頭轉動時只更新它們的旋轉
    property Component entry: Component { InstanceListEntry {} }

    function apply() {
        var data = tracks.length > 0 ? trackRows(tracks, t) : rows
        var n = Math.floor(data.length / stride), facingNow = []
        var grew = false
        while (pool.length < n) {
            pool.push(entry.createObject(list))
            grew = true
        }
        for (var i = 0; i < n; i++) {
            var k = i * stride, e = pool[i]
            e.position = Qt.vector3d(data[k], data[k + 1], data[k + 2])
            e.scale = Qt.vector3d(data[k + 3], data[k + 4], data[k + 5])
            if (data[k + 6] !== 0 || data[k + 7] !== 0 || data[k + 8] !== 0) {
                e.rotation = upTo(data[k + 6], data[k + 7], data[k + 8])
            } else {
                e.rotation = facing
                facingNow.push(e)
            }
            e.color = Qt.rgba(data[k + 9], data[k + 10], data[k + 11], data[k + 12])
        }
        facingEntries = facingNow
        if (grew || n !== shown) {
            instances = pool.slice(0, n)
            shown = n
        }
    }
    onRowsChanged: if (tracks.length === 0) apply()
    onTracksChanged: apply()
    onTChanged: if (tracks.length > 0) apply()
    onFacingChanged: {
        for (var i = 0; i < facingEntries.length; i++)
            facingEntries[i].rotation = facing
    }
    Component.onCompleted: apply()
}
