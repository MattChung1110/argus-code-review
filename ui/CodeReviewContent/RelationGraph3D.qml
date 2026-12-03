import QtQuick
import QtQuick.Controls
import QtQuick3D
import QtQuick3D.Helpers
import CodeReview
import CodeReviewBackend

// 功能地圖的 3D 關聯圖。中心是選到的項目,第 k 階在半徑 k × 110 的球面上。
//  - 打開或換中心時,關聯一階一階長出來;換中心時,原本就在圖上的節點會滑到新的位置,不會整張重來。
//  - 線是往外彎的弧線,顏色從來源的顏色漸漸變成目標的顏色、越靠近目標越亮;靠近目標的地方有箭頭,
//    線上還有像彗星一樣帶著尾巴的光點從來源流向目標。三種方式都在說「方向」。
//  - 節點是發光的核心包著一層玻璃殼,顏色代表種類(畫面、按鈕、函式、模組、資料表、資料);資料表是方塊。
//  - 滑鼠指著或點到一個節點:和它直接相連的線與節點變亮,其他的變淡。
// 拖曳旋轉、滾輪縮放、點一下看說明、點兩下換成以它為中心。
Item {
    id: rel

    property var graph: ({ "nodes": [], "edges": [] })
    readonly property var nodes: graph.nodes || []
    readonly property var edges: graph.edges || []
    readonly property int maxHop: {
        var top = 0
        for (var i = 0; i < nodes.length; i++)
            top = Math.max(top, nodes[i].hop)
        return top
    }
    property int pickedIndex: -1
    property int hoverIndex: -1
    property real zoom: 1
    property real yaw: 24
    property real pitch: -16
    property real time: 0
    property int rev: 0                                   // 鏡頭或位置變了:2D 標籤重算
    signal recentre(string nodeId)

    // 種類的顏色:色相彼此拉開(紫、橘、藍、灰、黃、綠),按鈕和函式一眼分得出來
    readonly property var colors: Constants.relationKinds
    readonly property var kindNames: ({ "screen": qsTr("畫面"), "action": qsTr("按鈕"), "function": qsTr("函式"),
                                        "module": qsTr("模組"), "table": qsTr("資料表"), "data": qsTr("資料") })
    function rgb(kind) { return Qt.color(colors[kind] || Constants.nodeDefault) }
    // 每一階的環境顏色:軌道、淡淡的一層球殼、節點的玻璃殼、名稱膠囊的框都用它(節點的核心仍然代表種類)
    readonly property var hopColors: Constants.relationHops
    function hopColor(hop) { return hopColors[Math.max(0, Math.min(5, hop))] }

    // ---- 長出來,與換中心時的滑動 ----
    property real reveal: 0
    property real morph: 1
    property var fromPos: ({})                            // 換中心前,這些節點在哪裡
    property var kept: ({})                               // 換中心前就在圖上的節點:直接滑過去,不重新長
    property var lastPos: ({})
    property string lastCentre: ""
    property int lastHop: 0
    // 後端每次有變動都會給一份新的圖;只有中心、階數或內容真的換了才重來,不然畫面會一直重播
    readonly property string signature: (graph.centre || "") + "|" + (graph.depth || 0) + "|" + nodes.length + "|" + edges.length
    onSignatureChanged: {
        pickedIndex = -1
        hoverIndex = -1
        grow.stop()
        slide.stop()
        var centre = graph.centre || ""
        var same = centre === lastCentre
        var keep = {}, from = {}, moved = 0
        if (!same && lastCentre !== "") {
            for (var i = 0; i < nodes.length; i++) {
                var old = lastPos[nodes[i].id]
                if (old !== undefined) {
                    keep[nodes[i].id] = true
                    from[nodes[i].id] = old
                    moved++
                }
            }
        }
        var pos = {}
        for (var j = 0; j < nodes.length; j++)
            pos[nodes[j].id] = Qt.vector3d(nodes[j].x, nodes[j].y, nodes[j].z)
        kept = same ? kept : keep
        fromPos = from
        // 同一個中心、多找幾階:已經在的不動,只長新的那幾階;少找幾階:直接收掉外圈
        var start = !same ? 0 : maxHop > lastHop ? lastHop : maxHop + 1
        lastPos = pos
        lastCentre = centre
        lastHop = maxHop
        reveal = start
        grow.from = start
        grow.to = maxHop + 1
        grow.duration = Backend.reduceMotion ? 0 : 620 * (maxHop + 1 - start)
        morph = moved > 0 && !Backend.reduceMotion ? 0 : 1
        if (morph < 1)
            slide.start()
        grow.start()
    }
    NumberAnimation { id: grow; target: rel; property: "reveal"; easing.type: Easing.InOutSine }
    NumberAnimation { id: slide; target: rel; property: "morph"; from: 0; to: 1; duration: 950; easing.type: Easing.InOutCubic }
    function shown(hop) { return Math.max(0, Math.min(1, rel.reveal - hop + 1)) }
    function nodeShown(i) {
        var n = nodes[i]
        return n === undefined ? 0 : kept[n.id] === true ? 1 : shown(n.hop)
    }
    function edgeShown(e) {
        var a = nodes[e.a], b = nodes[e.b]
        return a && b && kept[a.id] === true && kept[b.id] === true ? 1 : shown(e.hop)
    }
    function at(i) {
        var n = nodes[i]
        if (n === undefined)
            return Qt.vector3d(0, 0, 0)
        var to = Qt.vector3d(n.x, n.y, n.z)
        var f = rel.morph < 1 ? fromPos[n.id] : undefined
        return f === undefined ? to : f.plus(to.minus(f).times(rel.morph))
    }
    // 弧線的控制點:中點往外推(離中心越遠推越多),線就不會穿過中心擠成一團
    function control(a, b) {
        var mid = a.plus(b).times(0.5)
        var len = mid.length()
        var dir = len > 1 ? mid.times(1 / len) : Qt.vector3d(0, 1, 0)
        return mid.plus(dir.times(b.minus(a).length() * 0.26 + 18))
    }
    function curve(a, c, b, t) {
        var u = 1 - t
        return a.times(u * u).plus(c.times(2 * u * t)).plus(b.times(t * t))
    }
    function tangent(a, c, b, t) {
        return c.minus(a).times(2 * (1 - t)).plus(b.minus(c).times(2 * t))
    }
    // 從「向上」(0,1,0) 轉到 d 的四元數:讓圓錐的尖端朝向線的目標
    function towards(d) {
        var len = Math.sqrt(d.x * d.x + d.y * d.y + d.z * d.z)
        if (len < 0.0001)
            return Qt.quaternion(1, 0, 0, 0)
        var x = d.x / len, y = d.y / len, z = d.z / len
        if (y < -0.9999)
            return Qt.quaternion(0, 1, 0, 0)
        var w = 1 + y, ax = z, az = -x
        var n = Math.sqrt(w * w + ax * ax + az * az)
        return Qt.quaternion(w / n, ax / n, 0, az / n)
    }

    // ---- 滑鼠指著或點到的節點:和它直接相連的 ----
    readonly property int focusIndex: hoverIndex >= 0 ? hoverIndex : pickedIndex
    readonly property var linked: {
        var found = {}
        if (focusIndex < 0)
            return found
        found[focusIndex] = true
        for (var k = 0; k < edges.length; k++) {
            if (edges[k].a === focusIndex)
                found[edges[k].b] = true
            else if (edges[k].b === focusIndex)
                found[edges[k].a] = true
        }
        return found
    }

    // 哪些節點平常就顯示名稱:中心,再加上越靠近中心、關係越多的前幾個;其他的滑鼠指到才顯示
    readonly property var labelled: {
        var keep = {}, ranked = []
        for (var i = 0; i < nodes.length; i++) {
            if (nodes[i].hop === 0)
                keep[i] = true
            else
                ranked.push(i)
        }
        ranked.sort(function (a, b) { return (nodes[a].hop - nodes[b].hop) || ((nodes[b].degree || 0) - (nodes[a].degree || 0)) })
        var room = nodes.length <= 20 ? 20 : 10
        for (var k = 0; k < Math.min(room, ranked.length); k++)
            keep[ranked[k]] = true
        return keep
    }

    // ---- 線:所有的弧線放在同一個幾何體裡,每個頂點有自己的顏色(來源色 → 目標色,越靠近目標越亮)----
    readonly property int segments: edges.length > 400 ? 8 : 14
    readonly property var edgeMesh: {
        var pos = [], col = [], focus = rel.focusIndex, near = rel.linked
        for (var k = 0; k < edges.length; k++) {
            var e = edges[k]
            if (nodes[e.a] === undefined || nodes[e.b] === undefined)
                continue
            var g = edgeShown(e)
            if (g <= 0)
                continue
            var a = at(e.a), b = at(e.b), c = control(a, b)
            var ca = rgb(nodes[e.a].kind)                  // 線的顏色 = 出發那一端的種類(看得出從哪裡來)
            var level = focus < 0 ? 1 : (e.a === focus || e.b === focus) ? 1.6 : 0.16
            var steps = Math.max(1, Math.ceil(segments * g))
            var prev = a, prevT = 0
            for (var s = 1; s <= steps; s++) {
                var t = Math.min(g, s / segments)
                var p = curve(a, c, b, t)
                pos.push(prev, p)
                for (var q = 0; q < 2; q++) {
                    var tt = q === 0 ? prevT : t
                    var alpha = Math.min(1, (0.28 + 0.62 * tt) * level)
                    col.push(Qt.vector4d(ca.r, ca.g, ca.b, alpha))
                }
                prev = p
                prevT = t
            }
        }
        return { "pos": pos, "col": col }
    }
    // 箭頭與光點只畫最靠近中心的這些線(太多會拖慢)
    readonly property int flowCount: Math.min(edges.length, 140)

    // 背景的星點:固定的亂數,球面上淡淡的一層
    readonly property var stars: {
        var pts = [], seed = 7
        function rnd() { seed = (seed * 16807) % 2147483647; return seed / 2147483647 }
        for (var i = 0; i < 520; i++) {
            var u = rnd() * 2 - 1, th = rnd() * Math.PI * 2, r = 1600 + rnd() * 1400
            var s = Math.sqrt(1 - u * u)
            pts.push(Qt.vector3d(Math.cos(th) * s * r, u * r, Math.sin(th) * s * r))
        }
        return pts
    }

    // 轉動與流動只在醒著的時候跑:停手幾秒後睡著,畫面不再一直重畫;鏡頭動了再補算幾格標籤位置(R5-1)
    readonly property bool alive: visible && !Backend.reduceMotion && wake.awake
    IdleWake { id: wake }
    property int settling: 3
    function settle() { settling = 3 }
    onVisibleChanged: if (visible) { wake.poke(); settle() }
    onGraphChanged: { wake.poke(); settle() }
    onPickedIndexChanged: wake.poke()
    onYawChanged: settle()
    onPitchChanged: settle()
    onZoomChanged: { settle(); wake.poke() }
    onWidthChanged: settle()
    onHeightChanged: settle()
    onRevealChanged: settle()
    onMorphChanged: settle()
    FrameAnimation {
        running: rel.alive || (rel.visible && rel.settling > 0)
        onTriggered: {
            if (rel.settling > 0)
                rel.settling--
            if (rel.alive) {
                rel.time += frameTime
                if (!drag.active && rel.focusIndex < 0)
                    rel.yaw += frameTime * 2.6              // 沒在操作時慢慢轉,看得出前後
            }
            rel.rev++
        }
    }

    View3D {
        id: view
        anchors.fill: parent
        camera: camera
        renderMode: Backend.state === "scanning" || Backend.previewBusy === true || Backend.opening !== "" ? View3D.Inline : View3D.Offscreen
        environment: ExtendedSceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            // 反鋸齒 2 倍(R10-1;原本 4 倍):看不出差別,少佔約 30 MB
            antialiasingQuality: SceneEnvironment.Medium
            glowEnabled: true
            glowStrength: 0.9
            glowIntensity: 0.9
            glowBloom: 0.55
            glowHDRMinimumValue: 0.85
            glowLevel: ExtendedSceneEnvironment.GlowLevel.One | ExtendedSceneEnvironment.GlowLevel.Two | ExtendedSceneEnvironment.GlowLevel.Three
        }
        PerspectiveCamera {
            id: camera
            z: (170 + 110 * Math.max(1, rel.maxHop)) * 3.4 / rel.zoom
            Behavior on z { NumberAnimation { duration: 700; easing.type: Easing.InOutCubic } }
            clipNear: 5
            clipFar: 20000
            fieldOfView: 32
            onSceneTransformChanged: rel.rev++
        }
        DirectionalLight { eulerRotation: Qt.vector3d(-35, 40, 0); brightness: 1.8; ambientColor: Constants.alpha(Constants.ambientRel, 1) }
        DirectionalLight { eulerRotation: Qt.vector3d(25, -150, 0); brightness: 0.7; color: Constants.lightCool }
        PointLight { position: Qt.vector3d(0, 0, 0); brightness: 1.2; color: Constants.lightCyan; quadraticFade: 0.6 }

        // 星點(不跟著轉,當作遠處的背景)
        Model {
            geometry: ProceduralMesh { primitiveMode: ProceduralMesh.Points; positions: rel.stars }
            materials: PrincipledMaterial {
                lighting: PrincipledMaterial.NoLighting
                baseColor: Constants.alpha(Constants.lightSky, 1)
                alphaMode: PrincipledMaterial.Blend
                opacity: 0.45
            }
        }

        Node {
            id: spin
            eulerRotation: Qt.vector3d(rel.pitch, rel.yaw, 0)

            // 每一階的環境:一層很淡的彩色球殼 + 兩圈同色的軌道,顏色依階數不同
            Repeater3D {
                model: rel.maxHop
                delegate: Node {
                    id: shell
                    required property int index
                    readonly property real ring: (index + 1) * 110
                    readonly property color tone: rel.hopColor(index + 1)
                    readonly property real grown: rel.shown(index + 1)
                    Model {
                        source: "#Sphere"
                        scale: Qt.vector3d(shell.ring / 50, shell.ring / 50, shell.ring / 50)
                        opacity: 0.026 / (1 + shell.index * 1.2) * shell.grown
                        materials: PrincipledMaterial {
                            lighting: PrincipledMaterial.NoLighting
                            baseColor: shell.tone
                            alphaMode: PrincipledMaterial.Blend
                            cullMode: Material.FrontFaceCulling
                            depthDrawMode: Material.NeverDepthDraw
                        }
                    }
                    Repeater3D {
                        model: 2
                        delegate: Model {
                            required property int index
                            eulerRotation: index === 0 ? Qt.vector3d(8, 0, 4) : Qt.vector3d(80, 30, 0)
                            geometry: ProceduralMesh {
                                primitiveMode: ProceduralMesh.Lines
                                positions: {
                                    var pts = [], steps = 160, r = shell.ring
                                    for (var s = 0; s < steps; s++) {
                                        var a0 = s / steps * Math.PI * 2, a1 = (s + 1) / steps * Math.PI * 2
                                        pts.push(Qt.vector3d(Math.cos(a0) * r, 0, Math.sin(a0) * r),
                                                 Qt.vector3d(Math.cos(a1) * r, 0, Math.sin(a1) * r))
                                    }
                                    return pts
                                }
                            }
                            opacity: (index === 0 ? 0.42 : 0.16) * shell.grown
                            materials: PrincipledMaterial {
                                lighting: PrincipledMaterial.NoLighting
                                baseColor: shell.tone
                                alphaMode: PrincipledMaterial.Blend
                            }
                        }
                    }
                }
            }

            // 線
            Model {
                visible: rel.edgeMesh.pos.length > 0
                geometry: ProceduralMesh {
                    primitiveMode: ProceduralMesh.Lines
                    positions: rel.edgeMesh.pos
                    colors: rel.edgeMesh.col
                }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    vertexColorsEnabled: true
                    baseColor: Constants.white
                    alphaMode: PrincipledMaterial.Blend
                }
            }

            // 箭頭:弧線上靠近目標的地方,尖端沿著弧線朝向目標
            Repeater3D {
                model: rel.flowCount
                delegate: Model {
                    required property int index
                    readonly property var e: rel.edges[index]
                    readonly property vector3d a: rel.at(e ? e.a : 0)
                    readonly property vector3d b: rel.at(e ? e.b : 0)
                    readonly property vector3d c: rel.control(a, b)
                    readonly property bool lit: rel.focusIndex < 0 || (e && (e.a === rel.focusIndex || e.b === rel.focusIndex))
                    visible: e !== undefined && rel.edgeShown(e) >= 1
                    source: "#Cone"
                    position: rel.curve(a, c, b, 0.84)
                    rotation: rel.towards(rel.tangent(a, c, b, 0.84))
                    scale: Qt.vector3d(0.042, 0.10, 0.042)
                    opacity: lit ? 0.95 : 0.15
                    materials: PrincipledMaterial {
                        lighting: PrincipledMaterial.NoLighting
                        baseColor: e && rel.nodes[e.a] ? rel.colors[rel.nodes[e.a].kind] || Constants.primary : Constants.primary
                        alphaMode: PrincipledMaterial.Blend
                    }
                }
            }

            // 彗星:帶著兩節尾巴的光點,沿著弧線從來源流向目標
            Repeater3D {
                model: rel.flowCount
                delegate: Node {
                    id: comet
                    required property int index
                    readonly property var e: rel.edges[index]
                    readonly property vector3d a: rel.at(e ? e.a : 0)
                    readonly property vector3d b: rel.at(e ? e.b : 0)
                    readonly property vector3d c: rel.control(a, b)
                    readonly property real phase: (rel.time * 0.38 + index * 0.618) % 1
                    readonly property bool lit: rel.focusIndex < 0 || (e && (e.a === rel.focusIndex || e.b === rel.focusIndex))
                    readonly property color tone: e && rel.nodes[e.a] ? rel.colors[rel.nodes[e.a].kind] || Constants.primary : Constants.primary
                    readonly property real fade: Math.sin(Math.PI * phase) * (lit ? 1 : 0.15)
                    visible: e !== undefined && rel.edgeShown(e) >= 1
                    Repeater3D {
                        model: 3
                        delegate: Model {
                            required property int index
                            readonly property real t: Math.max(0, comet.phase - index * 0.035)
                            readonly property real size: [0.05, 0.034, 0.022][index]
                            source: "#Sphere"
                            position: rel.curve(comet.a, comet.c, comet.b, t)
                            scale: Qt.vector3d(size, size, size)
                            opacity: comet.fade * [1, 0.55, 0.28][index]
                            materials: PrincipledMaterial {
                                lighting: PrincipledMaterial.NoLighting
                                baseColor: index === 0 ? Qt.lighter(comet.tone, 1.55) : comet.tone
                                alphaMode: PrincipledMaterial.Blend
                            }
                        }
                    }
                }
            }

            // 節點:發光的核心 + 玻璃殼
            Repeater3D {
                model: rel.nodes.length
                delegate: Node {
                    id: orb
                    required property int index
                    readonly property var n: rel.nodes[index]
                    readonly property real grown: rel.nodeShown(index)
                    // 長出來時稍微彈一下(超過一點再回來)
                    readonly property real pop: grown >= 1 ? 1 : grown * (1 + 0.35 * Math.sin(Math.PI * grown))
                    readonly property real base: n.hop === 0 ? 0.5 : 0.2 + 0.05 * Math.min(4, Math.log(1 + (n.degree || 0)))
                    readonly property bool focused: index === rel.focusIndex
                    readonly property bool dim: rel.focusIndex >= 0 && rel.linked[index] !== true
                    property real bump: focused ? 1.3 : 1
                    Behavior on bump { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                    readonly property real s: base * pop * bump
                    readonly property color tone: rel.colors[n.kind] || Constants.nodeDefault
                    readonly property color ring: tone                                          // 玻璃殼和核心同一種顏色(種類);第幾階看環境的顏色
                    position: rel.at(index)
                    opacity: dim ? 0.22 : 1
                    Behavior on opacity { NumberAnimation { duration: 200 } }

                    Model {                                   // 核心:亮到會發光
                        source: orb.n.kind === "table" ? "#Cube" : "#Sphere"
                        eulerRotation: orb.n.kind === "table" ? Qt.vector3d(35, rel.time * 20, 45) : Qt.vector3d(0, 0, 0)
                        scale: Qt.vector3d(orb.s * 0.52, orb.s * 0.52, orb.s * 0.52)
                        materials: PrincipledMaterial {
                            lighting: PrincipledMaterial.NoLighting
                            baseColor: Qt.lighter(orb.tone, orb.n.hop === 0 || orb.focused ? 1.7 : 1.25)
                        }
                    }
                    Model {                                   // 玻璃殼:有光澤、半透明,拿來點選
                        objectName: "rel" + orb.index
                        pickable: true
                        source: orb.n.kind === "table" ? "#Cube" : "#Sphere"
                        eulerRotation: orb.n.kind === "table" ? Qt.vector3d(35, rel.time * 20, 45) : Qt.vector3d(0, 0, 0)
                        scale: Qt.vector3d(orb.s, orb.s, orb.s)
                        materials: PrincipledMaterial {
                            baseColor: orb.ring
                            roughness: 0.12
                            metalness: 0.0
                            clearcoatAmount: 1.0
                            clearcoatRoughnessAmount: 0.05
                            opacity: 0.34
                            alphaMode: PrincipledMaterial.Blend
                            emissiveFactor: Qt.vector3d(orb.ring.r * 0.22, orb.ring.g * 0.22, orb.ring.b * 0.22)
                        }
                    }
                }
            }

            // 中心:兩圈慢慢轉的光環
            Repeater3D {
                model: rel.nodes.length > 0 ? 2 : 0
                delegate: Model {
                    required property int index
                    readonly property real r: 26 + index * 9
                    position: rel.at(0)
                    eulerRotation: index === 0 ? Qt.vector3d(70, rel.time * 40, 0) : Qt.vector3d(rel.time * 30, 20, 60)
                    opacity: rel.nodeShown(0)
                    geometry: ProceduralMesh {
                        primitiveMode: ProceduralMesh.Lines
                        positions: {
                            var pts = [], steps = 72
                            for (var s = 0; s < steps; s++) {
                                var a0 = s / steps * Math.PI * 2, a1 = (s + 1) / steps * Math.PI * 2
                                pts.push(Qt.vector3d(Math.cos(a0) * r, 0, Math.sin(a0) * r), Qt.vector3d(Math.cos(a1) * r, 0, Math.sin(a1) * r))
                            }
                            return pts
                        }
                    }
                    materials: PrincipledMaterial {
                        lighting: PrincipledMaterial.NoLighting
                        baseColor: rel.nodes.length > 0 ? Qt.lighter(rel.colors[rel.nodes[0].kind] || Constants.primary, 1.3) : Constants.primary
                        alphaMode: PrincipledMaterial.Blend
                        opacity: 0.8
                    }
                }
            }
        }

        DragHandler {
            id: drag
            target: null
            property real y0: 0
            property real p0: 0
            onActiveChanged: if (active) { y0 = rel.yaw; p0 = rel.pitch; wake.poke() }
            onTranslationChanged: {
                wake.poke()
                rel.yaw = y0 + translation.x * 0.3
                rel.pitch = Math.max(-80, Math.min(80, p0 + translation.y * 0.3))
            }
        }
        WheelHandler {
            onWheel: function (event) { rel.zoom = Math.max(0.4, Math.min(3, rel.zoom * (event.angleDelta.y > 0 ? 1.12 : 1 / 1.12))) }
        }
        HoverHandler {
            id: hover
            onPointChanged: {
                wake.pokeAt(point.position)
                var hit = view.pick(point.position.x, point.position.y)
                var name = hit.objectHit ? hit.objectHit.objectName : ""
                rel.hoverIndex = name.indexOf("rel") === 0 ? Number(name.substring(3)) : -1
            }
            onHoveredChanged: if (!hovered) rel.hoverIndex = -1
        }
        TapHandler {
            onTapped: function (point) {
                var hit = view.pick(point.position.x, point.position.y)
                var name = hit.objectHit ? hit.objectHit.objectName : ""
                rel.pickedIndex = name.indexOf("rel") === 0 ? Number(name.substring(3)) : -1
            }
            onDoubleTapped: function (point) {
                var hit = view.pick(point.position.x, point.position.y)
                var name = hit.objectHit ? hit.objectHit.objectName : ""
                if (name.indexOf("rel") === 0)
                    rel.recentre(rel.nodes[Number(name.substring(3))].id)
            }
        }
    }

    // 名稱:小膠囊,前面有種類的顏色點
    Repeater {
        model: rel.nodes.length
        delegate: Rectangle {
            id: tag
            required property int index
            readonly property var n: rel.nodes[index]
            readonly property bool centre: n !== undefined && n.hop === 0
            readonly property bool wanted: rel.visible && n !== undefined && rel.nodeShown(index) >= 1
                     && (rel.labelled[index] === true || index === rel.focusIndex || (rel.focusIndex >= 0 && rel.linked[index] === true))
                     && !(rel.focusIndex >= 0 && rel.linked[index] !== true && !centre)
            readonly property vector3d p: {
                var bump = rel.rev
                return wanted ? view.mapFrom3DScene(spin.mapPositionToScene(rel.at(index))) : Qt.vector3d(0, 0, -1)
            }
            visible: wanted && p.z > 0
            x: Math.round(p.x + (centre ? 34 : 14))
            y: Math.round(p.y - height / 2)
            width: tagRow.implicitWidth + 16
            height: centre ? 30 : 22
            radius: height / 2
            color: Constants.alpha(Constants.panelInk, centre ? 0.86 : 0.72)
            border.width: 1
            readonly property color hopTone: n ? rel.hopColor(n.hop) : Constants.white
            border.color: centre ? Qt.rgba(tagDot.color.r, tagDot.color.g, tagDot.color.b, 0.9)
                                 : Qt.rgba(hopTone.r, hopTone.g, hopTone.b, index === rel.focusIndex ? 0.95 : 0.55)
            Row {
                id: tagRow
                x: 8
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Rectangle {
                    id: tagDot
                    anchors.verticalCenter: parent.verticalCenter
                    width: 7; height: 7
                    radius: tag.n && tag.n.kind === "table" ? 1 : 4
                    color: tag.n ? rel.colors[tag.n.kind] || Constants.nodeDefault : Constants.nodeDefault
                }
                Txt {
                    anchors.verticalCenter: parent.verticalCenter
                    text: tag.n ? tag.n.label : ""
                    width: Math.min(implicitWidth, tag.centre ? 320 : 220)
                    elide: Text.ElideRight
                    font.pixelSize: tag.centre ? Constants.sizeBody : Constants.sizeTiny
                    font.weight: tag.centre ? Font.Bold : Font.Normal
                    color: tag.centre || tag.index === rel.focusIndex ? Constants.ink : Constants.inkMuted
                }
                Txt {
                    visible: tag.centre || tag.index === rel.focusIndex
                    anchors.verticalCenter: parent.verticalCenter
                    text: tag.n ? rel.kindNames[tag.n.kind] || "" : ""
                    font.pixelSize: Constants.sizeTiny
                    color: tagDot.color
                }
            }
        }
    }
}
