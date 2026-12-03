import QtQuick
import QtQuick.Controls
import QtQuick3D
import QtQuick3D.Helpers
import CodeReview
import CodeReviewBackend

// 檢測範圍的結構圖:每個圓點是一個模組(資料夾),線是它們之間的匯入關係。
// 亮青色:這次要檢測的模組;淡青色:因為「連同相關的模組」一起檢測的;灰色:沿用上一次的結果。
// 橘色外圈:自從上一次檢測後有改過;紅點:有還沒處理的嚴重問題。點一下圓點就勾選或取消。
// mode 是 2d 或 3d;3D 可以拖曳旋轉、滾輪縮放。
Item {
    id: map

    property string mode: "2d"
    property bool pickable: true                // 點圓點勾選或取消(只有「指定範圍」時才可以點)
    property string labels: "scope"             // 名稱:scope(要檢查的、有改過的、滑鼠指著的)、all(全部)、none(只有滑鼠指著的)
    function labelShown(n, hovered) {
        if (hovered || map.labels === "all")
            return true
        if (map.labels === "none")
            return false
        if (n.label !== undefined)                  // 檔案的 3D:重點只顯示自己點選的(檔案多,全部顯示會疊在一起)
            return n.label || map.linked[map.nodes.indexOf(n)] === true
        return n.selected || n.viaRelated || n.changed > 0 || map.linked[map.nodes.indexOf(n)] === true
    }
    // 滑鼠指著的模組:它用到的(往外)與用到它的(往內)
    readonly property var linked: {
        var found = {}
        if (hoverIndex < 0)
            return found
        for (var k = 0; k < edges.length; k++) {
            if (edges[k][0] === hoverIndex)
                found[edges[k][1]] = true
            else if (edges[k][1] === hoverIndex)
                found[edges[k][0]] = true
        }
        return found
    }
    onHoverIndexChanged: lines.requestPaint()
    // 看不到時不丟掉資料(丟掉的話切回來要整個重建,會卡一下)
    property var shape: ({ "nodes": [], "edges": [], "hidden": 0 })
    // kind:module 畫模組(Backend.moduleMap);file 畫檔案(檢測台把檔案分層的資料轉好放在 source)
    property string kind: "module"
    property var legend: null                           // 圖例;null 用預設(檢測範圍的狀態)
    property var source: null
    readonly property var live: !visible ? null : kind === "file" ? source : Backend.moduleMap
    onLiveChanged: if (live) shape = live
    readonly property var nodes: shape.nodes || []
    readonly property var edges: shape.edges || []
    property int hoverIndex: -1
    readonly property int pad: 34

    // 顏色和檔案分層圖一樣:改過橘、這次要檢查青、相關淡青、沿用上一次灰
    function tone(n) {
        if (n.color)
            return n.color
        return n.changed > 0 ? Constants.high : n.selected ? Constants.primary : n.viaRelated ? Constants.tint(Constants.primary, 0.5) : Constants.contextMuted
    }
    function radius(n) { return 7 }                     // 每個模組一樣大(大小不代表什麼,只會擠成一團)
    function px(n) { return pad + n.x * (width - pad * 2) }
    function py(n) { return pad + n.y * (height - pad * 2) }

    // ---------- 2D ----------
    Item {
        id: flat
        anchors.fill: parent
        visible: map.mode === "2d"

        Canvas {
            id: lines
            anchors.fill: parent
            // 線:用到的 → 被用到的,有箭頭。兩端都要檢查的線是青色;滑鼠指著一個模組時,
            // 它用到的(橘色,往外)與用到它的(紫色,往內)變亮,其他變淡
            onPaint: {
                var ctx = getContext("2d")
                ctx.reset()
                var focus = map.hoverIndex
                for (var k = 0; k < map.edges.length; k++) {
                    var a = map.nodes[map.edges[k][0]], b = map.nodes[map.edges[k][1]]
                    if (!a || !b)
                        continue
                    var out = focus >= 0 && map.edges[k][0] === focus, into = focus >= 0 && map.edges[k][1] === focus
                    var hot = (a.selected || a.viaRelated) && (b.selected || b.viaRelated)
                    var color = out ? Constants.alpha(Constants.linkOut, 0.95) : into ? Constants.alpha(Constants.violet, 0.95)
                              : focus >= 0 ? Constants.alpha(Constants.slate, 0.07)
                              : hot ? Constants.alpha(Constants.primary, 0.7) : Constants.alpha(Constants.slateLight, 0.3)
                    var x1 = map.px(a), y1 = map.py(a), x2 = map.px(b), y2 = map.py(b)
                    var len = Math.sqrt((x2 - x1) * (x2 - x1) + (y2 - y1) * (y2 - y1))
                    if (len < 1)
                        continue
                    var ux = (x2 - x1) / len, uy = (y2 - y1) / len
                    var ex = x2 - ux * (map.radius(b) + 3), ey = y2 - uy * (map.radius(b) + 3)   // 停在目標的圓邊上
                    ctx.strokeStyle = color
                    ctx.fillStyle = color
                    ctx.lineWidth = out || into ? 2 : hot ? 1.4 : 1
                    // 稍微彎的線(往同一側彎),來回兩條線不會疊在一起
                    var cx = (x1 + ex) / 2 - uy * len * 0.12, cy = (y1 + ey) / 2 + ux * len * 0.12
                    ctx.beginPath()
                    ctx.moveTo(x1, y1)
                    ctx.quadraticCurveTo(cx, cy, ex, ey)
                    ctx.stroke()
                    var tx = ex - cx, ty = ey - cy, tl = Math.sqrt(tx * tx + ty * ty) || 1      // 箭頭順著彎曲的方向
                    ux = tx / tl; uy = ty / tl
                    var size = out || into ? 8 : 6                    // 箭頭
                    ctx.beginPath()
                    ctx.moveTo(ex, ey)
                    ctx.lineTo(ex - ux * size - uy * size * 0.55, ey - uy * size + ux * size * 0.55)
                    ctx.lineTo(ex - ux * size + uy * size * 0.55, ey - uy * size - ux * size * 0.55)
                    ctx.closePath()
                    ctx.fill()
                }
            }
        }
        Connections {
            target: map
            function onNodesChanged() { lines.requestPaint() }
            function onWidthChanged() { lines.requestPaint() }
            function onHeightChanged() { lines.requestPaint() }
        }

        Staged {
            id: staged
            source: map.mode === "2d" ? map.nodes : []
            batch: 40
        }
        Repeater {
            model: staged.model
            delegate: AbstractButton {
                id: dot
                required property int i
                readonly property var n: map.nodes[i] || ({ "x": 0, "y": 0, "files": 0, "key": "" })
                readonly property real r: map.radius(n)
                x: map.px(n) - r
                y: map.py(n) - r
                width: r * 2
                height: r * 2
                hoverEnabled: true
                Accessible.role: Accessible.Button
                Accessible.name: n.display || n.key
                onHoveredChanged: map.hoverIndex = hovered ? i : (map.hoverIndex === i ? -1 : map.hoverIndex)
                // 鍵盤:Tab 或上下鍵換模組(顯示它的說明),Enter 或空白鍵選取
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, dot, null, -1) }
                onActiveFocusChanged: {
                    if (activeFocus && focusReason !== Qt.MouseFocusReason)
                        map.hoverIndex = i
                    else if (!activeFocus && map.hoverIndex === i && !hovered)
                        map.hoverIndex = -1
                }
                onClicked: if (map.pickable) Backend.toggleScanModule(n.key)
                background: Rectangle {
                    radius: width / 2
                    color: map.tone(dot.n)
                    Rectangle {                                   // 要檢查的模組:外面一圈淡淡的光
                        visible: dot.n.selected || dot.n.viaRelated
                        anchors.centerIn: parent
                        width: parent.width + 12; height: width; radius: width / 2
                        color: "transparent"
                        border.width: 4
                        border.color: Constants.alpha(Constants.primary, dot.n.selected ? 0.18 : 0.08)
                    }
                    border.width: dot.visualFocus ? 2.5 : dot.hovered ? 1.5 : 0
                    border.color: dot.visualFocus ? Constants.focus : Constants.ink
                    Rectangle {
                        visible: dot.n.severe > 0
                        width: 6; height: 6; radius: 3
                        x: parent.width - 4; y: -2
                        color: Constants.critical
                    }
                }
                // 名稱:深色小膠囊,只顯示最後兩層資料夾(完整路徑在滑鼠指著時的說明裡)
                Rectangle {
                    visible: map.labelShown(dot.n, dot.hovered)
                    anchors.top: parent.bottom
                    anchors.topMargin: 4
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: dotLabel.implicitWidth + 10
                    height: 18
                    radius: 2
                    color: Constants.alpha(Constants.panelInkDeep, 0.82)
                    border.width: dot.n.selected ? 1 : 0
                    border.color: Constants.alpha(Constants.primary, 0.5)
                    z: dot.hovered ? 5 : 1
                    Txt {
                        id: dotLabel
                        anchors.centerIn: parent
                        text: dot.n.display || dot.n.key.split("/").slice(-2).join("/")
                        font.pixelSize: Constants.sizeTiny
                        color: dot.n.selected ? Constants.ink : Constants.inkMuted
                    }
                }
            }
        }
        LoadingVeil {
            busy: staged.busy
            progress: staged.progress
            text: Constants.plural(qsTr("正在畫出 %1 個模組…").arg(map.nodes.length))
        }
    }

    // ---------- 3D ----------
    Loader {
        id: solidLoader
        anchors.fill: parent
        // 看不到就拿掉(R5-1):原本建好之後一直留著,立體場景與它的畫面緩衝佔一百多 MB,離開了也不還
        active: map.mode === "3d" && map.visible
        onActiveChanged: if (!active) Backend.tidyMemory(true)
        asynchronous: true
        sourceComponent: View3D {
            id: view
            camera: camera
            environment: ExtendedSceneEnvironment {
                backgroundMode: SceneEnvironment.Transparent
                antialiasingMode: SceneEnvironment.MSAA
                glowEnabled: true
                glowStrength: 0.8
                glowIntensity: 0.7
                glowBloom: 0.35
                glowHDRMinimumValue: 0.9
            }
            // 正交鏡頭:遠近的球一樣大(大小不代表什麼,不能因為遠近看起來不一樣)
            OrthographicCamera {
                id: camera
                position: Qt.vector3d(0, 0, 1200)
                clipNear: 1; clipFar: 5000
                horizontalMagnification: Math.min(view.width, view.height) / (640 * view.zoom)
                verticalMagnification: horizontalMagnification
            }
            DirectionalLight { eulerRotation.x: -30; eulerRotation.y: -20; brightness: 1.1 }
            property real zoom: 1
            property real yaw: 48                         // 斜著看:每一層的圓盤攤開,不會疊成一條線
            property real pitch: -22

            Node {
                id: spin
                eulerRotation.x: view.pitch
                eulerRotation.y: view.yaw
                Model {
                    visible: links.positions.length > 0
                    geometry: ProceduralMesh {
                        id: links
                        primitiveMode: ProceduralMesh.Lines
                        // 每條線從用到的(暗)漸漸亮到被用到的;滑鼠指著的模組:往外橘、往內紫,其他淡掉
                        readonly property var built: {
                            var pos = [], col = [], focus = map.hoverIndex
                            for (var k = 0; k < map.edges.length; k++) {
                                var a = map.nodes[map.edges[k][0]], b = map.nodes[map.edges[k][1]]
                                if (!a || !b)
                                    continue
                                var out = focus >= 0 && map.edges[k][0] === focus, into = focus >= 0 && map.edges[k][1] === focus
                                var hot = (a.selected || a.viaRelated) && (b.selected || b.viaRelated)
                                var c = out ? [1.0, 0.6, 0.22] : into ? [0.71, 0.55, 1.0] : hot ? [0.31, 0.85, 0.92] : [0.6, 0.68, 0.8]
                                var alpha = out || into ? 1 : focus >= 0 ? 0.08 : hot ? 0.8 : 0.4
                                pos.push(Qt.vector3d(a.px * 240, a.py * 240, a.pz * 240), Qt.vector3d(b.px * 240, b.py * 240, b.pz * 240))
                                col.push(Qt.vector4d(c[0], c[1], c[2], alpha * 0.25), Qt.vector4d(c[0], c[1], c[2], alpha))
                            }
                            return { "pos": pos, "col": col }
                        }
                        positions: built.pos
                        colors: built.col
                    }
                    materials: PrincipledMaterial {
                        lighting: PrincipledMaterial.NoLighting
                        vertexColorsEnabled: true
                        baseColor: Constants.white
                        alphaMode: PrincipledMaterial.Blend
                    }
                }
                Repeater3D {
                    model: map.nodes.length
                    delegate: Model {
                        required property int index
                        readonly property var n: map.nodes[index] || ({ "px": 0, "py": 0, "pz": 0, "files": 1, "key": "" })
                        readonly property real s: (index === map.hoverIndex ? 13 : 9) / 26
                        objectName: n.key
                        source: "#Sphere"
                        pickable: true
                        position: Qt.vector3d(n.px * 240, n.py * 240, n.pz * 240)
                        scale: Qt.vector3d(s, s, s)
                        materials: PrincipledMaterial {
                            baseColor: map.tone(n)
                            roughness: 0.2
                            clearcoatAmount: 0.8
                            // 要檢查的模組會發光;有改過的帶一點橘色的光
                            emissiveFactor: n.changed > 0 ? Qt.vector3d(1.4, 0.7, 0.1) : n.selected ? Qt.vector3d(0.45, 1.3, 1.45)
                                          : n.viaRelated ? Qt.vector3d(0.15, 0.45, 0.5) : Qt.vector3d(0, 0, 0)
                        }
                    }
                }
            }
            // 名稱:3D 點投影到畫面上
            Repeater {
                model: map.nodes.length
                delegate: Txt {
                    required property int index
                    readonly property var n: map.nodes[index] || ({ "px": 0, "py": 0, "pz": 0, "key": "" })
                    readonly property vector3d p: {
                        var bump = view.yaw + view.pitch + view.zoom + view.width + view.height
                        return view.mapFrom3DScene(spin.mapPositionToScene(Qt.vector3d(n.px * 240, n.py * 240, n.pz * 240)))
                    }
                    visible: p.z > 0 && map.labelShown(n, index === map.hoverIndex)
                    x: Math.round(p.x - width / 2)
                    y: Math.round(p.y + 12)
                    text: n.display || n.key.split("/").slice(-2).join("/")
                    font.pixelSize: Constants.sizeTiny
                    color: n.selected ? Constants.ink : Constants.inkMuted
                    style: Text.Outline
                    styleColor: Constants.bg
                }
            }
            DragHandler {
                id: turn
                target: null
                property real y0: 0
                property real p0: 0
                onActiveChanged: if (active) { y0 = view.yaw; p0 = view.pitch }
                onTranslationChanged: {
                    view.yaw = y0 + translation.x * 0.35
                    view.pitch = Math.max(-80, Math.min(80, p0 + translation.y * 0.35))
                }
            }
            WheelHandler {
                onWheel: function (event) { view.zoom = Math.max(0.35, Math.min(2.5, view.zoom * (event.angleDelta.y > 0 ? 0.9 : 1.1))) }
            }
            HoverHandler {
                id: hover3d
                onPointChanged: {
                    var hit = view.pick(point.position.x, point.position.y)
                    var key = hit.objectHit ? hit.objectHit.objectName : ""
                    var found = -1
                    for (var k = 0; k < map.nodes.length && key !== ""; k++)
                        if (map.nodes[k].key === key) { found = k; break }
                    map.hoverIndex = found
                }
            }
            TapHandler {
                onTapped: function (point) {
                    var hit = view.pick(point.position.x, point.position.y)
                    if (map.pickable && hit.objectHit && hit.objectHit.objectName !== "")
                        map.kind === "file" ? Backend.toggleScanFile(hit.objectHit.objectName)
                                            : Backend.toggleScanModule(hit.objectHit.objectName)
                }
            }
        }
    }
    LoadingVeil {
        busy: solidLoader.status === Loader.Loading
        expected: 1.5
        text: qsTr("正在建立 3D 結構圖…")
    }

    // 滑鼠指著的模組:名稱、檔案、改過、問題、為什麼
    Rectangle {
        readonly property var n: map.hoverIndex >= 0 ? map.nodes[map.hoverIndex] : null
        visible: n !== null && n !== undefined
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.margins: 12
        z: 30
        width: Math.min(parent.width - 24, tipText.implicitWidth + 24)
        height: tipText.implicitHeight + 16
        radius: 8
        color: Constants.alpha(Constants.panelInk, 0.94)
        border.width: 1
        border.color: Constants.line
        Txt {
            id: tipText
            x: 12; y: 8
            width: Math.min(implicitWidth, map.width - 48)
            wrapMode: Text.WordWrap
            font.pixelSize: Constants.sizeSmall
            text: parent.n && parent.n.tip ? parent.n.tip + (map.pickable ? "\n" + qsTr("點一下加入或取消") : "")
                : parent.n ? parent.n.key + "\n" + Constants.plural(qsTr("%1 個檔案").arg(parent.n.files))
                             + (parent.n.changed > 0 ? qsTr(",%1 個改過或新加").arg(parent.n.changed) : "")
                             + (parent.n.open > 0 ? Constants.plural(qsTr(",%1 個問題").arg(parent.n.open)) : "")
                             + "\n" + parent.n.why
                             + "\n" + (parent.n.selected ? qsTr("這次會檢測(點一下取消)") : parent.n.viaRelated ? qsTr("相關模組,會一起檢測")
                                                       : qsTr("沿用上一次的結果(點一下加入)")) : ""
        }
    }
    // 圖例(窄的時候自動換行)
    Flow {
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 10
        width: parent.width - 20
        layoutDirection: Qt.RightToLeft
        spacing: 12
        z: 30
        Repeater {
            model: map.legend !== null ? map.legend : [{ "c": Constants.high, "t": qsTr("上一次之後改過") }, { "c": Constants.primary, "t": qsTr("這次要檢查") },
                    { "c": Constants.tint(Constants.primary, 0.5), "t": qsTr("相關,一起檢查") }, { "c": Constants.contextMuted, "t": qsTr("沿用上一次") },
                    { "c": Constants.linkOut, "t": qsTr("線:指著的那一個用到的") }, { "c": Constants.violet, "t": qsTr("線:用到它的") },
                    { "c": Constants.critical, "t": qsTr("小紅點:有嚴重問題") }]
            delegate: Row {
                required property var modelData
                spacing: 5
                Rectangle { width: 10; height: 10; radius: 5; color: modelData.c; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: modelData.t; font.pixelSize: Constants.sizeTiny; muted: true }
            }
        }
    }
    Txt {
        visible: (map.shape.hidden || 0) > 0
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 10
        z: 30
        font.pixelSize: Constants.sizeTiny
        muted: true
        text: qsTr("模組太多,圖上只畫最需要檢測的 %1 個,其餘 %2 個在清單裡").arg(map.nodes.length).arg(map.shape.hidden)
    }
}
