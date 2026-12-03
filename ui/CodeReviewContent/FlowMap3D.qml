import QtQuick
import QtQuick.Controls
import QtQuick3D
import QtQuick3D.Helpers
import QtQuick.Shapes
import CodeReview
import CodeReviewBackend
import "Declutter.js" as Declutter

// 資料流向圖(3D):和總覽的網狀圖同一種畫法,一顆半透明、發光的球。
//
// 怎麼讀:
//   球心是資料表(資料最後待的地方);中間那一層是處理資料的檔案;最外層的左半邊是來源(資料從哪裡進來),
//   右半邊是出口(資料送到哪裡去)。所以資料大致是從左邊進來、穿過中間、進到球心,再從右邊出去。
//   線的顏色:從外部進來(青)、讀資料表(綠)、寫資料表(黃)、呼叫別的檔案(藍)、送到出口(橘)、未驗證的外部輸入(紅)。
//   線上的亮點往資料流動的方向走。有紅色外環的節點:有未驗證的外部輸入經過它。
//
// 操作和網狀圖一樣:左鍵拖曳旋轉,右鍵或中鍵拖曳移動,滾輪縮放,點節點選取(再點空白處取消)。
Item {
    id: map

    readonly property var graph: Backend.flowGraph
    readonly property var nodes: graph.nodes || []
    readonly property var edges: graph.edges || []
    readonly property var columns: graph.columns || []
    readonly property string chosen: Backend.flowNode.id || ""
    // 動畫只在醒著的時候跑:停手幾秒後睡著,不再一直重畫(R5-1)
    readonly property bool alive: visible && !Backend.reduceMotion && wake.awake
    IdleWake { id: wake }
    onVisibleChanged: if (visible) wake.poke()
    onChosenChanged: wake.poke()
    onSearchTextChanged: wake.poke()
    onNodeFilterChanged: wake.poke()
    onLineFilterChanged: wake.poke()
    property int hovered: -1
    // 搜尋與篩選:不符合的節點變暗,只畫兩端都符合、種類也符合的線
    property string searchText: ""
    property string nodeFilter: ""               // "" / tainted / source / module / table / sink
    property string lineFilter: ""               // "" / input / read / write / call / output / tainted / twoWay
    readonly property bool filtering: searchText !== "" || nodeFilter !== "" || lineFilter !== ""
    readonly property var pass: {
        var out = [], needle = searchText.toLowerCase()
        for (var i = 0; i < nodes.length; i++) {
            var n = nodes[i], ok = true
            if (nodeFilter === "tainted")
                ok = n.tainted && n.kind !== "table"
            else if (nodeFilter !== "")
                ok = n.kind === nodeFilter
            if (ok && needle !== "") {
                var text = (n.label + " " + (n.detail || "")).toLowerCase()
                var fns = n.functions || []
                for (var f = 0; f < fns.length; f++)
                    text += " " + fns[f].name.toLowerCase()
                ok = text.indexOf(needle) >= 0
            }
            out.push(ok)
        }
        return out
    }
    readonly property var matches: {
        var out = []
        if (searchText === "")
            return out
        for (var i = 0; i < nodes.length && out.length < 8; i++)
            if (pass[i])
                out.push(i)
        return out
    }
    function edgeShown(edge) {
        if (lineFilter === "twoWay" ? !edge.twoWay : lineFilter !== "" && bucket(edge) !== lineFilter)
            return false
        if (searchText !== "" || nodeFilter !== "")
            return pass[edge.a] || pass[edge.b]
        return true
    }
    property real zoom: 1
    property vector3d pan: Qt.vector3d(0, 0, 0)
    property int rev: 0                          // 鏡頭或球動過就加一,平面的標籤跟著重算位置
    property bool ready: false
    property real flowT: 0
    property real beat: 0
    property real spinAngle: 0
    readonly property real coreR: 150
    readonly property real midR: 380
    readonly property real outerR: 640

    Component.onCompleted: { ready = true; rev++ }
    // ---- 第一次建立分段(R10-1)----
    // 一次全部建好的話,第一格要畫的東西太多(發光效果的畫布、幾百個球、幾百條線、箭頭與名稱),
    // 繪圖執行緒那一格要半秒,畫面停住。分成三格:先只有背景、星塵與發光效果,下一格加上節點,
    // 再下一格才加上連線、箭頭、外環與名稱。每一格畫完(frameSwapped)才進下一段;看不到這張圖時不往下建
    property int stage: 0
    readonly property bool built: stage >= 2
    Connections {
        target: map.Window.window
        enabled: map.stage < 2
        function onFrameSwapped() { if (map.visible) map.stage++ }
    }
    NumberAnimation on flowT { from: 0; to: 1; duration: 2800; loops: Animation.Infinite; running: map.alive }
    SequentialAnimation on beat {
        loops: Animation.Infinite; running: map.alive
        NumberAnimation { from: 0; to: 1; duration: 1400; easing.type: Easing.InOutSine }
        NumberAnimation { from: 1; to: 0; duration: 1400; easing.type: Easing.InOutSine }
    }
    // 沒有在操作、也沒有選取時,整顆球慢慢轉,看得出前後
    NumberAnimation on spinAngle {
        from: 0; to: 360; duration: 150000; loops: Animation.Infinite
        running: map.alive && map.chosen === "" && !turnDrag.active && !panDrag.active
    }
    onSpinAngleChanged: rev++
    onZoomChanged: { rev++; wake.poke() }
    onPanChanged: { rev++; wake.poke() }
    onWidthChanged: rev++
    onHeightChanged: rev++

    // 每一種節點有幾個(排位置要用)
    readonly property var counts: {
        var c = { "source": 0, "module": 0, "table": 0, "sink": 0 }
        for (var i = 0; i < nodes.length; i++)
            c[nodes[i].kind]++
        return c
    }
    readonly property var order: {
        var seen = { "source": 0, "module": 0, "table": 0, "sink": 0 }, out = []
        for (var i = 0; i < nodes.length; i++)
            out.push(seen[nodes[i].kind]++)
        return out
    }
    // 節點的位置:資料表在球心附近,檔案在中間那層,來源在外層的左邊,出口在外層的右邊
    function at(index) {
        var node = nodes[index]
        if (!node)
            return Qt.vector3d(0, 0, 0)
        var k = order[index], n = Math.max(1, counts[node.kind]), turn = k * 2.399963 + 0.7
        if (node.kind === "table" || node.kind === "module") {
            var r = node.kind === "table" ? (n === 1 ? 0 : coreR * Math.min(1.4, 0.7 + n * 0.06)) : midR
            var y = 1 - 2 * (k + 0.5) / n, ring = Math.sqrt(Math.max(0, 1 - y * y))
            return Qt.vector3d(ring * Math.cos(turn) * r, y * r, ring * Math.sin(turn) * r)
        }
        var side = node.kind === "source" ? -1 : 1
        var x = 1 - (k + 0.5) / n * 0.55, wide = Math.sqrt(Math.max(0, 1 - x * x))
        return Qt.vector3d(side * x * outerR, wide * Math.cos(turn) * outerR, wide * Math.sin(turn) * outerR)
    }
    function tone(node) {
        return node.kind === "source" ? Constants.primary : node.kind === "table" ? Constants.ok
             : node.kind === "sink" ? Constants.high : Constants.nodeClean
    }
    function edgeTone(edge) {
        return edge.tainted ? Constants.critical : edge.kind === "read" ? Constants.ok : edge.kind === "write" ? Constants.medium
             : edge.kind === "input" ? Constants.primary : edge.kind === "output" ? Constants.high : Constants.linkNormal
    }
    function bucket(edge) { return edge.tainted ? "tainted" : edge.kind }
    function related(index) {
        if (chosen === "" && filtering) {
            if (pass[index] && lineFilter === "")
                return true
            // 篩選中:符合的節點,以及和它之間有線留下來的節點
            for (var k = 0; k < edges.length; k++)
                if ((edges[k].a === index || edges[k].b === index) && edgeShown(edges[k])
                        && (lineFilter !== "" || pass[edges[k].a] || pass[edges[k].b]))
                    return true
            return false
        }
        if (chosen === "" || nodes[index].id === chosen)
            return true
        for (var i = 0; i < edges.length; i++)
            if ((edges[i].from === chosen && edges[i].b === index) || (edges[i].to === chosen && edges[i].a === index))
                return true
        return false
    }
    function project(v) {
        rev
        return ready ? view.mapFrom3DScene(spin.mapPositionToScene(v)) : Qt.vector3d(-999, -999, -1)
    }
    function nodeSize(node) {
        return node.kind === "module" ? 0.34 + Math.min(0.42, node.count * 0.035) : node.kind === "table" ? 0.36 : 0.44
    }
    // 連線依顏色分成幾組,每組合成一個幾何體;和選取的節點有關的另外一組,最亮
    readonly property var lines: {
        var out = { "input": [], "read": [], "write": [], "call": [], "output": [], "tainted": [], "lit": [] }
        if (!built)
            return out
        for (var i = 0; i < edges.length; i++) {
            var e = edges[i], a = at(e.a), b = at(e.b)
            if (chosen === "" && !edgeShown(e))
                continue
            var mine = chosen !== "" && (e.from === chosen || e.to === chosen)
            var list = mine ? out.lit : out[bucket(e)]
            list.push(a); list.push(b)
        }
        return out
    }

    // ---- 重複很多次的東西:一種一張實例表,一個 Model 畫完(R10-1 instancing)----
    // 原本一個箭頭是一個 Node 加一個 Model(259 條線、雙向的兩端各一個 = 518 組),一個光點一個 Model,
    // 一個紅色外環一個 Model:切到 3D 的那一刻要一次建立上千個物件(畫面停住),之後也一直佔著記憶體。
    // 箭頭:一個小圓錐,尖端指向資料去的那一端;雙向的兩端各一個(見 RowInstances 的 rows)
    readonly property var arrowRows: {
        var out = []
        if (edges.length > 400 || !built)
            return out
        for (var i = 0; i < edges.length; i++) {
            var e = edges[i]
            var mine = chosen !== "" && (e.from === chosen || e.to === chosen)
            if (chosen === "" ? !edgeShown(e) : !mine)
                continue
            var hue = mine ? Constants.glow : edgeTone(e), w = mine ? 0.11 : 0.085, h = mine ? 0.26 : 0.2
            for (var back = 0; back < (e.twoWay ? 2 : 1); back++) {
                var from = back ? e.b : e.a, to = back ? e.a : e.b
                var a = at(from), b = at(to), length = Math.max(1, a.minus(b).length())
                var p = b.plus(a.minus(b).times((nodeSize(nodes[to]) * 50 + 20) / length))
                out.push(p.x, p.y, p.z, w, h, w, b.x - a.x, b.y - a.y, b.z - a.z, hue.r, hue.g, hue.b, mine ? 1 : 0.9)
            }
        }
        return out
    }
    // 流動的亮點:往資料流動的方向走;雙向的走過去再走回來(見 RowInstances 的 tracks)
    readonly property var sparkTracks: {
        var out = []
        if (!alive || edges.length > 220 || !built)
            return out
        for (var i = 0; i < edges.length; i++) {
            var e = edges[i]
            if (chosen === "" ? !edgeShown(e) : !(e.from === chosen || e.to === chosen))
                continue
            var a = at(e.a), b = at(e.b), hue = edgeTone(e)
            out.push(a.x, a.y, a.z, b.x, b.y, b.z, (i * 0.37) % 1, e.twoWay ? 1 : 0, 0.07,
                     Math.min(1, hue.r * 1.6 + 0.3), Math.min(1, hue.g * 1.6 + 0.3), Math.min(1, hue.b * 1.6 + 0.3), 1)
        }
        return out
    }
    // 紅色外環:有未驗證的外部輸入經過的節點(資料表除外)
    readonly property var taintRows: {
        var out = []
        for (var i = 0; built && i < nodes.length; i++) {
            var n = nodes[i]
            if (!n.tainted || n.kind === "table" || !related(i))
                continue
            var p = at(i), wide = nodeSize(n) * (chosen === n.id ? 1.2 : hovered === i ? 1.1 : 1) * 74
            out.push(p.x, p.y, p.z, wide, wide, wide, 0, 0, 0, 1, 1, 1, 1)
        }
        return out
    }

    Rectangle {
        id: backdrop
        anchors.fill: parent
        radius: Constants.cardRadius
        color: Constants.space
        clip: true
        Repeater {
            model: [{ "x": 0.50, "y": 0.50, "r": 0.50, "c": Constants.nebulaBlue, "a": 0.20 }, { "x": 0.16, "y": 0.14, "r": 0.34, "c": Constants.nebulaViolet, "a": 0.09 }]
            delegate: Shape {
                id: glow
                required property var modelData
                readonly property real r: Math.max(backdrop.width, backdrop.height) * modelData.r
                x: backdrop.width * modelData.x - r
                y: backdrop.height * modelData.y - r
                width: r * 2
                height: r * 2
                opacity: modelData.a
                ShapePath {
                    strokeWidth: -1
                    fillGradient: RadialGradient {
                        centerX: glow.r; centerY: glow.r; focalX: glow.r; focalY: glow.r
                        centerRadius: glow.r
                        GradientStop { position: 0; color: glow.modelData.c }
                        GradientStop { position: 1; color: "transparent" }
                    }
                    PathRectangle { width: glow.r * 2; height: glow.r * 2 }
                }
            }
        }
        Shape {
            id: vignette
            readonly property real r: Math.sqrt(backdrop.width * backdrop.width + backdrop.height * backdrop.height) / 2
            anchors.fill: parent
            ShapePath {
                strokeWidth: -1
                fillGradient: RadialGradient {
                    centerX: backdrop.width / 2; centerY: backdrop.height / 2
                    focalX: backdrop.width / 2; focalY: backdrop.height / 2
                    centerRadius: vignette.r
                    GradientStop { position: 0; color: "transparent" }
                    GradientStop { position: 0.55; color: "transparent" }
                    GradientStop { position: 1; color: Constants.vignette }
                }
                PathRectangle { width: backdrop.width; height: backdrop.height }
            }
        }
    }

    Txt {
        anchors.centerIn: parent
        visible: map.nodes.length === 0
        muted: true
        text: qsTr("這個專案沒有找到讀寫外部資料或資料表的函式。")
    }

    View3D {
        // 檢測進行中才直接畫進畫面:那時候先畫到另一張圖再貼上的方式會偶爾整片空白一格(閃一下)
        renderMode: Backend.state === "scanning" || Backend.previewBusy === true || Backend.opening !== "" ? View3D.Inline : View3D.Offscreen
        id: view
        anchors.fill: parent
        camera: camera
        visible: map.nodes.length > 0

        environment: ExtendedSceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            // 反鋸齒 2 倍(R10-1;原本 4 倍):看不出差別,少佔約 30 MB
            antialiasingQuality: SceneEnvironment.Medium
            glowEnabled: true
            glowStrength: 0.9
            glowIntensity: 0.85
            glowBloom: 0.45
            glowHDRMinimumValue: 0.9
            glowUseBicubicUpscale: true
            glowLevel: ExtendedSceneEnvironment.GlowLevel.One | ExtendedSceneEnvironment.GlowLevel.Two
                       | ExtendedSceneEnvironment.GlowLevel.Three
        }

        Node {
            id: pivot
            position: map.pan
            eulerRotation: Qt.vector3d(-14, 0, 0)
            PerspectiveCamera {
                id: camera
                z: 2500 * map.zoom
                clipNear: 10
                clipFar: 40000
                fieldOfView: 40
                onSceneTransformChanged: map.rev++
                Behavior on z { enabled: !Backend.reduceMotion; NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
            }
        }
        DirectionalLight { eulerRotation: Qt.vector3d(-38, 46, 0); brightness: 2.3; ambientColor: Constants.ambient3d }
        DirectionalLight { eulerRotation: Qt.vector3d(24, -140, 0); brightness: 0.55; color: Constants.fillLight }

        // 遠處的星塵:不跟著球轉,轉動時看得出前後
        RandomInstancing {
            id: dust
            instanceCount: 520
            randomSeed: 23
            position: InstanceRange { from: Qt.vector3d(-4200, -2600, -4200); to: Qt.vector3d(4200, 2600, 4200) }
            scale: InstanceRange { from: Qt.vector3d(0.014, 0.014, 0.014); to: Qt.vector3d(0.04, 0.04, 0.04); proportional: true }
            color: InstanceRange { from: Constants.starFrom; to: Constants.starTo }
        }
        Model {
            source: "#Sphere"
            instancing: dust
            materials: PrincipledMaterial { lighting: PrincipledMaterial.NoLighting; baseColor: Constants.white; opacity: 0.5; alphaMode: PrincipledMaterial.Blend }
        }

        Node {
            id: spin
            eulerRotation.y: map.spinAngle

            // 單位圓(三個互相垂直),給球面的框線和節點的外環共用
            ProceduralMesh {
                id: ringGeometry
                primitiveMode: ProceduralMesh.Lines
                positions: {
                    var out = [], n = 64
                    for (var axis = 0; axis < 3; axis++)
                        for (var i = 0; i < n; i++) {
                            var a = i * 2 * Math.PI / n, b = (i + 1) * 2 * Math.PI / n
                            var p = [Math.cos(a), Math.sin(a)], q = [Math.cos(b), Math.sin(b)]
                            out.push(axis === 0 ? Qt.vector3d(p[0], p[1], 0) : axis === 1 ? Qt.vector3d(p[0], 0, p[1]) : Qt.vector3d(0, p[0], p[1]))
                            out.push(axis === 0 ? Qt.vector3d(q[0], q[1], 0) : axis === 1 ? Qt.vector3d(q[0], 0, q[1]) : Qt.vector3d(0, q[0], q[1]))
                        }
                    return out
                }
            }
            // 三層球面的框線:很淡,只是讓人看得出有三層
            Repeater3D {
                model: [map.coreR * 1.25, map.midR, map.outerR]
                delegate: Model {
                    required property real modelData
                    required property int index
                    geometry: ringGeometry
                    scale: Qt.vector3d(modelData, modelData, modelData)
                    eulerRotation: Qt.vector3d(index * 31, index * 47, 0)
                    materials: PrincipledMaterial {
                        lighting: PrincipledMaterial.NoLighting
                        baseColor: Constants.linkMesh
                        alphaMode: PrincipledMaterial.Blend
                        opacity: map.chosen === "" ? 0.16 : 0.05
                        depthDrawMode: Material.NeverDepthDraw
                    }
                }
            }

            // 連線
            Repeater3D {
                model: [{ "k": "call", "c": Constants.linkNormal, "o": 0.55 }, { "k": "input", "c": Constants.primary, "o": 0.75 },
                        { "k": "read", "c": Constants.ok, "o": 0.8 }, { "k": "write", "c": Constants.medium, "o": 0.85 },
                        { "k": "output", "c": Constants.high, "o": 0.75 }, { "k": "tainted", "c": Constants.critical, "o": 1.0 }]
                delegate: Model {
                    id: wires
                    required property var modelData
                    visible: mesh.positions.length > 0
                    geometry: ProceduralMesh { id: mesh; primitiveMode: ProceduralMesh.Lines; positions: map.lines[wires.modelData.k] }
                    materials: PrincipledMaterial {
                        lighting: PrincipledMaterial.NoLighting
                        baseColor: wires.modelData.c
                        alphaMode: PrincipledMaterial.Blend
                        opacity: map.chosen === "" ? wires.modelData.o : 0.07
                        depthDrawMode: Material.NeverDepthDraw
                        Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : 220 } }
                    }
                }
            }
            Model {
                visible: litMesh.positions.length > 0
                geometry: ProceduralMesh { id: litMesh; primitiveMode: ProceduralMesh.Lines; positions: map.lines.lit }
                materials: PrincipledMaterial { lighting: PrincipledMaterial.NoLighting; baseColor: Constants.glow; depthDrawMode: Material.NeverDepthDraw }
            }
            // 流動的亮點:往資料流動的方向走(全部是同一個 Model;位置跟著 flowT 算)
            Model {
                objectName: "flowSparks"
                visible: map.alive && sparks.count > 0
                source: "#Sphere"
                instancing: RowInstances { id: sparks; tracks: map.sparkTracks; t: map.flowT }
                materials: PrincipledMaterial { lighting: PrincipledMaterial.NoLighting; baseColor: Constants.white }
            }

            // 箭頭:一個小圓錐,尖端指向資料去的那一端。雙向的兩端各一個(全部是同一個 Model)
            Model {
                objectName: "flowArrows"
                visible: arrows.count > 0
                source: "#Cone"
                instancing: RowInstances { id: arrows; rows: map.arrowRows }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.white
                    alphaMode: PrincipledMaterial.Blend
                }
            }

            // 紅色外環:有未驗證的外部輸入經過這裡(全部是同一個 Model;三個互相垂直的圈跟著節拍慢慢轉)
            Model {
                objectName: "flowTaintRings"
                visible: taints.count > 0
                geometry: ringGeometry
                instancing: RowInstances {
                    id: taints
                    rows: map.taintRows
                    facing: Quaternion.fromEulerAngles(0, map.beat * 24, 0)       // 繞 Y 轉 beat * 24 度
                }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.critical
                    alphaMode: PrincipledMaterial.Blend
                    opacity: 0.55 + 0.35 * map.beat
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            // 白色外圈:選取中(整張圖只有一個)
            Model {
                readonly property int sel: {
                    for (var i = 0; i < map.nodes.length; i++)
                        if (map.nodes[i].id === map.chosen)
                            return i
                    return -1
                }
                visible: sel >= 0
                geometry: ringGeometry
                position: map.at(Math.max(0, sel))
                readonly property real wide: sel >= 0 ? map.nodeSize(map.nodes[sel]) * 1.2 * 92 : 1
                scale: Qt.vector3d(wide, wide, wide)
                materials: PrincipledMaterial { lighting: PrincipledMaterial.NoLighting; baseColor: Constants.white; depthDrawMode: Material.NeverDepthDraw }
            }

            // 節點:半透明、有高光的玻璃球(和網狀圖一樣)。資料表是方塊。每個節點只有一個 Model
            Repeater3D {
                model: map.stage >= 1 ? map.nodes : []
                delegate: Model {
                    id: cell
                    required property var modelData
                    required property int index
                    readonly property int nodeIndex: index
                    readonly property bool mine: map.chosen === modelData.id
                    readonly property bool dim: !map.related(index)
                    readonly property color hue: map.tone(modelData)
                    readonly property real size: map.nodeSize(modelData) * (mine ? 1.2 : map.hovered === index ? 1.1 : 1)
                    position: map.at(index)
                    source: modelData.kind === "table" ? "#Cube" : "#Sphere"
                    pickable: true
                    scale: modelData.kind === "table" ? Qt.vector3d(size * 0.8, size * 0.8, size * 0.8) : Qt.vector3d(size, size, size)
                    eulerRotation: modelData.kind === "table" ? Qt.vector3d(28, 36, 0) : Qt.vector3d(0, 0, 0)
                    materials: PrincipledMaterial {
                        baseColor: cell.dim ? Constants.cellDim : cell.hue
                        roughness: 0.22
                        specularAmount: 1
                        clearcoatAmount: 0.6
                        clearcoatRoughnessAmount: 0.15
                        alphaMode: PrincipledMaterial.Blend
                        opacity: cell.dim ? 0.3 : 1
                        emissiveFactor: {
                            var gain = cell.dim ? 0.02 : cell.mine ? 1.1 : map.hovered === cell.index ? 0.7 : 0.32
                            return Qt.vector3d(cell.hue.r * gain, cell.hue.g * gain, cell.hue.b * gain)
                        }
                        Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : 220 } }
                    }
                }
            }
        }
    }

    // ---- 操作:左鍵旋轉、右鍵或中鍵移動、滾輪縮放、點節點選取 ----
    function nearest(x, y) {
        var best = -1, near = 26
        for (var i = 0; i < nodes.length; i++) {
            if (chosen !== "" && !related(i))
                continue
            var p = project(at(i))
            if (p.z <= 0)
                continue
            var d = Math.sqrt(Math.pow(p.x - x, 2) + Math.pow(p.y - y, 2))
            if (d < near) { near = d; best = i }
        }
        return best
    }
    function hit(x, y) {
        var found = view.pick(x, y)
        if (found.objectHit && found.objectHit.nodeIndex !== undefined)
            return found.objectHit.nodeIndex
        return nearest(x, y)                       // 沒有正好點到球:找畫面上最近的節點,小節點也選得到
    }
    DragHandler {
        id: turnDrag
        target: null
        acceptedButtons: Qt.LeftButton
        property vector3d from
        property real fromSpin
        onActiveChanged: if (active) { from = pivot.eulerRotation; fromSpin = map.spinAngle }
        onTranslationChanged: {
            pivot.eulerRotation = Qt.vector3d(Math.max(-89, Math.min(89, from.x - translation.y * 0.3)), from.y - translation.x * 0.3, 0)
            map.rev++
            wake.poke()
        }
    }
    DragHandler {
        id: panDrag
        target: null
        acceptedButtons: Qt.MiddleButton | Qt.RightButton
        property vector3d from
        onActiveChanged: if (active) from = map.pan
        onTranslationChanged: {
            var perPixel = camera.z * 2 * Math.tan(camera.fieldOfView * Math.PI / 360) / Math.max(1, view.height)
            map.pan = from.minus(camera.right.times(translation.x * perPixel)).plus(camera.up.times(translation.y * perPixel))
        }
    }
    WheelHandler {
        onWheel: function (event) { map.zoom = Math.max(0.25, Math.min(4, map.zoom * (event.angleDelta.y > 0 ? 1 / 1.15 : 1.15))) }
    }
    HoverHandler {
        onPointChanged: {
            wake.pokeAt(point.position)
            if (turnDrag.active || panDrag.active)
                return
            map.hovered = map.hit(point.position.x, point.position.y)
        }
        onHoveredChanged: if (!hovered) map.hovered = -1
        cursorShape: map.hovered >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor
    }
    TapHandler {
        onTapped: function (eventPoint) {
            var index = map.hit(eventPoint.position.x, eventPoint.position.y)
            Backend.selectFlowNode(index >= 0 ? map.nodes[index].id : "")
        }
        onDoubleTapped: { map.zoom = 1; map.pan = Qt.vector3d(0, 0, 0); pivot.eulerRotation = Qt.vector3d(-14, 0, 0) }
    }

    // ---- 節點名稱:畫在 3D 畫面上面的平面文字,跟著節點走;可以直接點名稱選取 ----
    // 名稱不疊在一起(R10-1,和資料庫 3D 一樣用 Declutter):選到的、滑鼠指著的先放,再來是來源、出口、資料表,
    // 再來是有未驗證輸入的檔案;和已經放好的名稱重疊的就不顯示(原本大型專案的檔案名稱擠成一整片,一個都看不清楚)
    function wantsLabel(i) {
        var n = nodes[i]
        return related(i) && (chosen !== "" || hovered === i || n.kind !== "module" || n.tainted || counts.module <= 24)
    }
    // 哪些名稱要顯示:拖曳時鏡頭一動 rev 會連加好幾次,每次都重排一百多個名稱太慢(拖曳卡 0.3 秒)。
    // 改成同一輪事件只重排一次(labelRev);位置直接算,不經過 project(),才不會又跟著 rev 每次重算
    property int labelRev: 0
    onRevChanged: Qt.callLater(map.bumpLabels)
    function bumpLabels() { labelRev++ }
    readonly property var labelKeep: {
        var bump = labelRev, rects = []
        if (!ready || !built || view.width <= 0)
            return ({})
        for (var i = 0; i < nodes.length; i++) {
            if (!wantsLabel(i))
                continue
            var spot = view.mapFrom3DScene(spin.mapPositionToScene(at(i))), n = nodes[i]
            if (spot.z <= 0)
                continue
            var mine = chosen === n.id
            var w = (n.label || "").length * (mine ? 7.6 : 6.4) + 8
            var prio = mine || hovered === i ? 3 : n.kind !== "module" ? 2 : n.tainted ? 1 : 0
            rects.push({ "i": i, "x": spot.x - w / 2, "y": spot.y + 14 + nodeSize(n) * 18 / zoom, "w": w, "h": mine ? 22 : 18, "prio": prio })
        }
        return Declutter.keep(rects, 2)
    }
    readonly property int labelCount: {
        var n = 0
        for (var k in labelKeep)
            n++
        return n
    }
    Repeater {
        model: map.nodes
        delegate: AbstractButton {
            Accessible.role: Accessible.Button
            Accessible.name: tag.modelData.label
            id: tag
            required property var modelData
            required property int index
            readonly property vector3d spot: map.project(map.at(index))
            readonly property bool mine: map.chosen === modelData.id
            // 檔案很多時,平常只標出來源、出口、資料表與有風險的檔案;選取之後標出有關的全部
            visible: spot.z > 0 && map.labelKeep[index] === true
            x: spot.x - width / 2
            y: spot.y + 14 + map.nodeSize(modelData) * 18 / map.zoom
            padding: 3
            onClicked: Backend.selectFlowNode(modelData.id)
            background: Rectangle {
                radius: 4
                color: tag.mine ? Constants.tagChosen : tag.hovered || map.hovered === tag.index ? Constants.tagBg : "transparent"
                border.width: tag.mine ? 1 : 0
                border.color: map.tone(tag.modelData)
            }
            contentItem: Txt {
                text: tag.modelData.kind === "source" || tag.modelData.kind === "sink" ? Constants.tx(tag.modelData.label) : tag.modelData.label
                font.family: tag.modelData.kind === "module" || tag.modelData.kind === "table" ? Constants.codeFamily : Constants.textFamily
                font.pixelSize: tag.mine ? Constants.sizeSmall : Constants.sizeTiny
                font.weight: tag.mine ? Font.Bold : Font.Normal
                color: tag.mine || map.hovered === tag.index ? Constants.ink : tag.modelData.tainted && tag.modelData.kind !== "table" ? Constants.taintedText : Constants.inkMuted
                style: Text.Outline
                styleColor: Constants.space
            }
        }
    }

    // ---- 左上:搜尋與篩選 ----
    Column {
        id: finder
        x: 16; y: 14
        spacing: 8
        visible: map.nodes.length > 0
        Field {
            id: searchBox
            width: 340
            placeholderText: qsTr("搜尋檔案、資料表、函式名稱")
            onTextChanged: map.searchText = text.trim()
            onAccepted: if (map.matches.length > 0) Backend.selectFlowNode(map.nodes[map.matches[0]].id)
        }
        Row {
            spacing: 6
            Repeater {
                model: [{ "k": "", "t": qsTr("全部") }, { "k": "tainted", "t": qsTr("有未驗證輸入") }, { "k": "source", "t": qsTr("來源") },
                        { "k": "module", "t": qsTr("檔案") }, { "k": "table", "t": qsTr("資料表") }, { "k": "sink", "t": qsTr("出口") }]
                delegate: AbstractButton {
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: chip.modelData.t
                    id: chip
                    required property var modelData
                    readonly property bool on: map.nodeFilter === modelData.k
                    height: 28
                    width: chipText.implicitWidth + 24
                    hoverEnabled: true
                    onClicked: map.nodeFilter = modelData.k
                    background: Rectangle {
                        radius: 14
                        color: chip.on ? Constants.primarySoft : chip.hovered ? Constants.hover : Constants.raised
                        border.width: 1
                        border.color: chip.on ? Constants.primary : "transparent"
                    }
                    contentItem: Txt {
                        id: chipText
                        text: chip.modelData.t
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        font.pixelSize: Constants.sizeTiny
                        color: chip.on ? Constants.primaryStrong : Constants.inkMuted
                    }
                }
            }
        }
        Row {
            spacing: 6
            Repeater {
                model: [{ "k": "", "t": qsTr("所有的線"), "c": Constants.inkMuted }, { "k": "input", "t": qsTr("從外部進來"), "c": Constants.primary },
                        { "k": "read", "t": qsTr("讀資料表"), "c": Constants.ok }, { "k": "write", "t": qsTr("寫資料表"), "c": Constants.medium },
                        { "k": "call", "t": qsTr("呼叫"), "c": Constants.linkNormal }, { "k": "output", "t": qsTr("送到出口"), "c": Constants.high },
                        { "k": "tainted", "t": qsTr("未驗證"), "c": Constants.critical }, { "k": "twoWay", "t": qsTr("雙向"), "c": Constants.glow }]
                delegate: AbstractButton {
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: lineChip.modelData.t
                    id: lineChip
                    required property var modelData
                    readonly property bool on: map.lineFilter === modelData.k
                    height: 26
                    width: lineRow.width + 20
                    hoverEnabled: true
                    onClicked: map.lineFilter = modelData.k
                    background: Rectangle {
                        radius: 13
                        color: lineChip.on ? Constants.chipOn : lineChip.hovered ? Constants.hover : Constants.chipIdle
                        border.width: lineChip.on ? 1 : 0
                        border.color: lineChip.modelData.c
                    }
                    contentItem: Item {
                        Row {
                            id: lineRow
                            anchors.centerIn: parent
                            spacing: 5
                            Rectangle { visible: lineChip.modelData.k !== ""; width: 12; height: 2; radius: 1; color: lineChip.modelData.c; anchors.verticalCenter: parent.verticalCenter }
                            Txt { text: lineChip.modelData.t; font.pixelSize: 11; color: lineChip.on ? Constants.ink : Constants.inkMuted }
                        }
                    }
                }
            }
        }
        // 搜尋結果:點一個就選到它
        Column {
            visible: map.searchText !== ""
            width: 340
            Txt {
                visible: map.matches.length === 0
                text: qsTr("沒有符合的節點")
                muted: true
                font.pixelSize: Constants.sizeTiny
            }
            Repeater {
                model: map.matches
                delegate: AbstractButton {
                    Accessible.role: Accessible.ListItem
                    Accessible.name: found.node.label
                    id: found
                    required property int modelData
                    readonly property var node: map.nodes[modelData]
                    width: 340
                    height: 30
                    hoverEnabled: true
                    onClicked: Backend.selectFlowNode(node.id)
                    onHoveredChanged: map.hovered = hovered ? modelData : -1
                    background: Rectangle { radius: Constants.radius; color: found.hovered ? Constants.hover : Constants.tagBg }
                    contentItem: Row {
                        leftPadding: 10
                        spacing: 8
                        Rectangle { width: 8; height: 8; radius: found.node.kind === "table" ? 1 : 4; color: map.tone(found.node); anchors.verticalCenter: parent.verticalCenter }
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            width: 290
                            elide: Text.ElideMiddle
                            text: found.node.label + (found.node.kind === "module" ? "  " + found.node.detail : "")
                            font.pixelSize: Constants.sizeSmall
                        }
                    }
                }
            }
        }
    }

    // ---- 左下:怎麼讀這張圖 ----
    Column {
        x: 16
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 46
        spacing: 4
        visible: map.nodes.length > 0
        Txt {
            text: map.chosen === "" ? qsTr("球心是資料表,中間是處理資料的檔案,左邊是來源,右邊是出口。箭頭與亮點是資料流動的方向;兩端都有箭頭、亮點來回走的是雙向")
                                    : qsTr("只顯示和選取的節點有關的線;點空白處取消選取")
            color: Constants.inkMuted
            font.pixelSize: Constants.sizeTiny
        }
        Row {
            spacing: 14
            Repeater {
                model: [{ "t": qsTr("來源"), "c": Constants.primary, "n": map.counts.source }, { "t": qsTr("檔案"), "c": Constants.nodeClean, "n": map.counts.module },
                        { "t": qsTr("資料表"), "c": Constants.ok, "n": map.counts.table }, { "t": qsTr("出口"), "c": Constants.high, "n": map.counts.sink }]
                delegate: Row {
                    required property var modelData
                    spacing: 5
                    Rectangle { width: 10; height: 10; radius: modelData.t === qsTr("資料表") ? 1 : 5; color: modelData.c; anchors.verticalCenter: parent.verticalCenter }
                    Txt { text: modelData.t + " " + modelData.n; color: Constants.inkFaint; font.pixelSize: 11 }
                }
            }
        }
    }
    ActionButton {
        glyph: Constants.icoFit
        anchors.right: parent.right
        anchors.rightMargin: 16
        y: 14
        implicitHeight: 34
        visible: map.chosen !== "" || map.zoom !== 1 || map.pan.length() > 0.5 || map.filtering
        text: qsTr("回到全景")
        onClicked: { Backend.selectFlowNode(""); map.searchText = ""; map.nodeFilter = ""; map.lineFilter = ""; searchBox.clear(); map.zoom = 1; map.pan = Qt.vector3d(0, 0, 0); pivot.eulerRotation = Qt.vector3d(-14, 0, 0) }
    }
}
