import QtQuick
import QtQuick3D
import QtQuick3D.Helpers
import CodeReview
import CodeReviewBackend
import "Declutter.js" as Declutter

// 資料庫結構的立體圖。重點是「方向」:誰參照誰一眼看得出來。
//   一張資料表是一塊板子(像一張卡片),欄位越多板子越厚。
//   由上到下分層:最上面一層是「不參照別人」的表(被大家依賴的基礎資料,例如使用者、商品);
//   往下每一層都參照上面的表。所以外鍵的箭頭一律由下往上:從「有外鍵的表」指向「被參照的表」。
//   每條外鍵是一根管子,靠近被參照的那一端有箭頭,還有一顆光點沿著管子往箭頭的方向流動。
//   每一層有一圈很淡的環,標出這是第幾層;沒有任何外鍵的表另外排在最下面的外圈。
//   橘色是沒有主鍵的表;選到的表是青色,和它有外鍵關係的表保持明亮,其餘變暗。
// 操作:拖曳旋轉,滾輪縮放,點一塊板子選那張表(和平面圖、右邊的明細是同一個選取)。
// 沒有在操作時整張圖慢慢轉;系統設定成減少動態時不轉、光點不流動。
Item {
    id: graph

    property var tables: []
    property var relations: []
    property string picked: ""
    signal chosen(string name)

    // 轉動與光點只在醒著的時候跑:停手幾秒後睡著,不再每一格都重畫(R5-1)
    readonly property bool alive: visible && !Backend.reduceMotion && wake.awake
    IdleWake { id: wake }
    onVisibleChanged: if (visible) { wake.poke(); settle() }
    onPickedChanged: wake.poke()
    onAllNamesChanged: { wake.poke(); settle() }
    // 名稱與層的說明跟著畫面重算位置:動畫在跑時每一格算;睡著之後只有鏡頭動了才再算幾格
    property int settling: 3
    function settle() { settling = 3 }
    onYawChanged: settle()
    onPitchChanged: settle()
    onZoomChanged: settle()
    onWidthChanged: settle()
    onHeightChanged: settle()
    onTablesChanged: settle()
    readonly property real layerGap: 150               // 兩層之間的高度
    property real yaw: 28
    property real pitch: -18
    property real zoom: 1
    property int rev: 0                                // 每畫一格加一,名稱的位置跟著重算
    property int hoverIndex: -1                        // 滑鼠指著的那一張表
    property bool allNames: false                      // 使用者要求標出全部名稱
    // 被參照最多的表(表很多時,至少把這些的名稱標出來)
    readonly property var busiest: {
        var count = {}
        for (var k = 0; k < links.length; k++)
            count[links[k].to] = (count[links[k].to] || 0) + 1
        return Object.keys(count).sort(function (a, b) { return count[b] - count[a] }).slice(0, 30)
                     .map(function (s) { return Number(s) })
    }
    function named(i) {
        if (allNames || tables.length <= 60 || i === hoverIndex || i === pickedIndex)
            return true
        return level[i] === 0 || busiest.indexOf(i) >= 0
    }
    property real flow: 0                              // 光點沿著管子走到哪裡(0 到 1,一直循環)
    // 這張表的名稱要不要出現在候選裡(選了一張表時只留它和有外鍵關係的表;否則照 named)
    function wantsName(i) {
        if (!(linked(i) || i === hoverIndex))
            return false
        return focusing ? linked(i) || i === hoverIndex : named(i)
    }
    // 名稱標籤不疊在一起(R5-1):選到的、滑鼠指著的先放,再來是第一層與被參照最多的表,最後其他的;
    // 和已經放好的重疊就不顯示(滑鼠指過去照樣看得到名稱)。標籤大小照名稱的字數估(程式字型,每個字約 6.7 像素)
    readonly property var labelShown: {
        var bump = rev
        if (!visible || view.width <= 0)
            return ({})
        var rects = [], count = Math.min(tables.length, 150)
        for (var i = 0; i < count; i++) {
            if (!wantsName(i))
                continue
            var at = view.mapFrom3DScene(spin.mapPositionToScene(points[i] || Qt.vector3d(0, 0, 0)))
            if (at.z <= 0)
                continue
            var chosen = i === pickedIndex
            var w = (tables[i].name || "").length * 6.7 + 16 + (chosen ? 48 : 0)
            var prio = chosen || i === hoverIndex ? 3 : focusing ? 2 : level[i] === 0 || busiest.indexOf(i) >= 0 ? 1 : 0
            rects.push({ "i": i, "x": at.x - w / 2, "y": at.y + 14, "w": w, "h": 22, "prio": prio })
        }
        // 已經佔住的地方:每一層的說明、下面的說明文字與右下角的按鈕。名稱不壓在它們上面
        var blocked = []
        for (var k = 0; k < layerTags.count; k++) {
            var tag = layerTags.itemAt(k)
            if (tag && tag.visible)
                blocked.push({ "x": tag.x, "y": tag.y, "w": tag.width, "h": tag.height })
        }
        blocked.push({ "x": hintText.x, "y": hintText.y, "w": hintText.width, "h": hintText.height })
        if (namesButton.visible)
            blocked.push({ "x": namesButton.x, "y": namesButton.y, "w": namesButton.width, "h": namesButton.height })
        return Declutter.keep(rects, 4, blocked)
    }

    readonly property var indexOf: {
        var map = {}
        for (var i = 0; i < tables.length; i++)
            map[tables[i].name] = i
        return map
    }
    // 整理過的外鍵:兩端都在清單裡、不是自己指向自己、同一對表只留一條
    readonly property var links: {
        var out = [], seen = {}
        for (var r = 0; r < relations.length; r++) {
            var a = indexOf[relations[r].from], b = indexOf[relations[r].to]
            if (a === undefined || b === undefined || a === b || seen[a + ">" + b])
                continue
            seen[a + ">" + b] = true
            out.push({ "from": a, "to": b })
        }
        return out
    }
    // 每張表在第幾層:不參照別人的是第 0 層;其他的是「它參照的表裡最深的那一層」再加一。互相參照(循環)的不再往下加。
    readonly property var level: {
        var n = tables.length, out = [], targets = [], touched = []
        for (var i = 0; i < n; i++) { out.push(0); targets.push([]); touched.push(false) }
        for (var k = 0; k < links.length; k++) {
            targets[links[k].from].push(links[k].to)
            touched[links[k].from] = true; touched[links[k].to] = true
        }
        for (var round = 0; round < n; round++) {          // 最多做 n 輪就一定穩定;有循環時也會停
            var changed = false
            for (var t = 0; t < n; t++) {
                var deepest = -1
                for (var j = 0; j < targets[t].length; j++)
                    deepest = Math.max(deepest, out[targets[t][j]])
                if (deepest + 1 > out[t] && deepest + 1 <= round + 1) { out[t] = deepest + 1; changed = true }
            }
            if (!changed)
                break
        }
        var last = 0
        for (var m = 0; m < n; m++)
            last = Math.max(last, out[m])
        for (var s = 0; s < n; s++)
            if (!touched[s])
                out[s] = last + 1                          // 沒有任何外鍵的表:排在最下面另外一圈
        return out
    }
    readonly property bool hasLoose: {
        for (var i = 0; i < tables.length; i++) {
            var linked = false
            for (var k = 0; k < links.length; k++)
                if (links[k].from === i || links[k].to === i) { linked = true; break }
            if (!linked) return true
        }
        return false
    }
    readonly property int layers: {
        var most = 0
        for (var i = 0; i < level.length; i++)
            most = Math.max(most, level[i])
        return tables.length > 0 ? most + 1 : 0
    }
    // 每一層有幾張表、這一層的環多大
    readonly property var rings: {
        var counts = []
        for (var l = 0; l < layers; l++)
            counts.push(0)
        for (var i = 0; i < level.length; i++)
            counts[level[i]]++
        var out = []
        for (var k = 0; k < layers; k++)
            out.push({ "count": counts[k], "radius": counts[k] <= 1 ? 0 : Math.min(360, 70 + counts[k] * 26),
                       "y": ((layers - 1) / 2 - k) * layerGap,
                       "loose": hasLoose && k === layers - 1 })
        return out
    }
    readonly property var points: {
        var out = [], placed = []
        for (var l = 0; l < layers; l++)
            placed.push(0)
        for (var i = 0; i < tables.length; i++) {
            var ring = rings[level[i]]
            var angle = ring.count <= 1 ? 0 : (placed[level[i]] / ring.count) * 2 * Math.PI + level[i] * 0.6
            placed[level[i]]++
            out.push(Qt.vector3d(Math.cos(angle) * ring.radius, ring.y, Math.sin(angle) * ring.radius))
        }
        return out
    }
    readonly property real span: Math.max(360, layers * layerGap, 520)

    readonly property int pickedIndex: indexOf[picked] !== undefined ? indexOf[picked] : -1
    // 選到的表有幾條外鍵。一條都沒有時,其他的表不用變暗(沒有「有關的」可以對比)
    readonly property int pickedLinks: {
        var count = 0
        for (var k = 0; k < links.length; k++)
            if (links[k].from === pickedIndex || links[k].to === pickedIndex)
                count++
        return count
    }
    readonly property bool focusing: pickedIndex >= 0 && pickedLinks > 0
    function linked(i) {                               // 和選到的表有沒有外鍵關係(沒有在對比時都算有)
        if (!focusing || i === pickedIndex)
            return true
        for (var k = 0; k < links.length; k++)
            if ((links[k].from === pickedIndex && links[k].to === i) || (links[k].to === pickedIndex && links[k].from === i))
                return true
        return false
    }
    function litLink(k) { return focusing && (links[k].from === pickedIndex || links[k].to === pickedIndex) }
    // 一個單位圓的線段(每一層的環用它放大)
    readonly property var circle: {
        var out = []
        for (var s = 0; s < 72; s++) {
            var a = s / 72 * 2 * Math.PI, b = (s + 1) / 72 * 2 * Math.PI
            out.push(Qt.vector3d(Math.cos(a), 0, Math.sin(a))); out.push(Qt.vector3d(Math.cos(b), 0, Math.sin(b)))
        }
        return out
    }

    FrameAnimation {
        running: graph.visible && (graph.alive || graph.settling > 0)
        onTriggered: {
            if (graph.settling > 0)
                graph.settling--
            if (graph.alive && !rotate.active && !pointer.hovered)
                graph.yaw = (graph.yaw + frameTime * 6) % 360
            if (graph.alive)
                graph.flow = (graph.flow + frameTime * 0.45) % 1
            graph.rev++
        }
    }

    View3D {
        // 檢測進行中才直接畫進畫面:那時候先畫到另一張圖再貼上的方式會偶爾整片空白一格(閃一下)
        renderMode: Backend.state === "scanning" || Backend.previewBusy === true || Backend.opening !== "" ? View3D.Inline : View3D.Offscreen
        id: view
        anchors.fill: parent
        camera: camera
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            // 反鋸齒 2 倍(R10-1;原本 4 倍):看不出差別,少佔約 30 MB
            antialiasingQuality: SceneEnvironment.Medium
        }
        PerspectiveCamera { id: camera; z: (graph.span * 1.95 + 260) * graph.zoom; fieldOfView: 34; clipFar: 9000 }
        DirectionalLight { eulerRotation: Qt.vector3d(-40, 35, 0); brightness: 2.4; color: Constants.lightWarm }
        DirectionalLight { eulerRotation: Qt.vector3d(25, -150, 0); brightness: 1.3; color: Constants.lightFill }

        Node {
            id: spin
            eulerRotation: Qt.vector3d(graph.pitch, graph.yaw, 0)

            // 每一層的環:薄薄的一圈,讓人看得出「這幾張表在同一層」
            Repeater3D {
                model: graph.rings.length
                delegate: Model {
                    required property int index
                    readonly property var ring: graph.rings[index]
                    readonly property real size: Math.max(ring.radius, 60) + 70
                    geometry: ProceduralMesh { primitiveMode: ProceduralMesh.Lines; positions: graph.circle }
                    position: Qt.vector3d(0, ring.y - 16, 0)
                    scale: Qt.vector3d(size, 1, size)
                    materials: PrincipledMaterial {
                        lighting: PrincipledMaterial.NoLighting
                        baseColor: ring.loose ? Constants.looseRing : index === 0 ? Constants.primary : Constants.linkNormal
                        alphaMode: PrincipledMaterial.Blend
                        opacity: index === 0 ? 0.55 : 0.3
                    }
                }
            }

            // 外鍵:一根管子(從有外鍵的表到被參照的表)、靠近終點的箭頭、沿著管子流動的光點
            Repeater3D {
                model: graph.links.length
                delegate: Node {
                    id: link
                    required property int index
                    readonly property var info: graph.links[index] || ({ "from": 0, "to": 0 })
                    readonly property vector3d a: graph.points[info.from] || Qt.vector3d(0, 0, 0)
                    readonly property vector3d b: graph.points[info.to] || Qt.vector3d(0, 1, 0)
                    readonly property real length: a.minus(b).length()
                    readonly property bool lit: graph.litLink(index)
                    readonly property bool dim: graph.focusing && !lit
                    readonly property color tone: lit ? Constants.glow : Constants.linkNormal
                    Node {
                        position: link.a.plus(link.b).times(0.5)
                        rotation: Quaternion.lookAt(link.a, link.b)
                        Model {                                 // 管子
                            source: "#Cylinder"
                            eulerRotation.x: 90
                            scale: Qt.vector3d(link.lit ? 0.034 : 0.022, link.length / 100, link.lit ? 0.034 : 0.022)
                            materials: PrincipledMaterial {
                                lighting: PrincipledMaterial.NoLighting
                                baseColor: link.tone
                                alphaMode: PrincipledMaterial.Blend
                                opacity: link.dim ? 0.1 : link.lit ? 0.95 : 0.5
                            }
                        }
                        Model {                                 // 箭頭:停在被參照的那張表前面,尖端指向它
                            source: "#Cone"
                            position: Qt.vector3d(0, 0, -(link.length / 2 - 62))
                            eulerRotation.x: -90
                            scale: Qt.vector3d(0.2, 0.44, 0.2)
                            materials: PrincipledMaterial {
                                lighting: PrincipledMaterial.NoLighting
                                baseColor: link.lit ? Constants.white : Constants.skyPale
                                alphaMode: PrincipledMaterial.Blend
                                opacity: link.dim ? 0.12 : 1
                            }
                        }
                        Model {                                 // 光點:從有外鍵的表流向被參照的表
                            id: pulse
                            visible: graph.alive && !link.dim
                            source: "#Sphere"
                            readonly property real along: (graph.flow + link.index * 0.173) % 1
                            position: Qt.vector3d(0, 0, link.length / 2 - 30 - along * (link.length - 80))
                            scale: Qt.vector3d(0.075, 0.075, 0.075)
                            materials: PrincipledMaterial {
                                lighting: PrincipledMaterial.NoLighting
                                baseColor: Constants.white
                                alphaMode: PrincipledMaterial.Blend
                                opacity: Math.sin(pulse.along * Math.PI)        // 兩端淡出,不會突然出現
                            }
                        }
                    }
                }
            }

            // 資料表:一塊板子。欄位越多越厚
            Repeater3D {
                model: graph.tables.length
                delegate: Model {
                    required property int index
                    readonly property var table: graph.tables[index] || ({ "name": "", "columns": [], "hasPk": true })
                    readonly property bool chosen: index === graph.pickedIndex || index === graph.hoverIndex
                    readonly property bool near: graph.linked(index) || index === graph.hoverIndex
                    readonly property real thick: 0.16 + 0.018 * Math.min(table.columns.length, 20)
                    readonly property color tone: chosen ? Constants.primary : table.hasPk === false ? Constants.high
                                                         : graph.level[index] === 0 && graph.links.length > 0 ? Constants.tableBase : Constants.tablePlain
                    objectName: table.name
                    source: "#Cube"
                    pickable: true
                    position: graph.points[index] || Qt.vector3d(0, 0, 0)
                    scale: Qt.vector3d(chosen ? 0.86 : 0.74, thick, chosen ? 0.6 : 0.5)
                    materials: PrincipledMaterial {
                        baseColor: near ? tone : Constants.tableDim
                        metalness: 0.2
                        roughness: 0.28
                        specularAmount: 0.9
                        clearcoatAmount: 0.5
                        alphaMode: PrincipledMaterial.Blend
                        opacity: near ? 0.96 : 0.3
                        emissiveFactor: chosen ? Qt.vector3d(tone.r * 0.9, tone.g * 0.9, tone.b * 0.9)
                                               : near ? Qt.vector3d(tone.r * 0.22, tone.g * 0.22, tone.b * 0.22) : Qt.vector3d(0, 0, 0)
                    }
                }
            }
        }
    }

    // 每一層的說明:貼在那一層的環「畫面上最左邊的那一點」旁邊(R5-1)。
    // 原本固定貼在畫面左邊、高度用環的中心,轉動之後環傾斜了,說明就對不上那一圈
    Repeater {
        id: layerTags
        model: graph.rings.length
        delegate: Txt {
            objectName: "layerLabel"
            required property int index
            readonly property var ring: graph.rings[index]
            readonly property vector3d at: {
                var bump = graph.rev
                if (!graph.visible || view.width <= 0)
                    return Qt.vector3d(0, 0, -1)
                var r = Math.max(ring.radius, 60) + 70, best = null
                for (var s = 0; s < 36; s++) {
                    var a = s / 36 * 2 * Math.PI
                    var p = view.mapFrom3DScene(spin.mapPositionToScene(Qt.vector3d(Math.cos(a) * r, ring.y - 16, Math.sin(a) * r)))
                    if (p.z > 0 && (best === null || p.x < best.x))
                        best = p
                }
                return best === null ? Qt.vector3d(0, 0, -1) : best
            }
            visible: at.z > 0 && graph.links.length > 0
            x: Math.max(8, Math.round(at.x - implicitWidth - 10))
            y: Math.round(at.y - height / 2)
            color: index === 0 ? Constants.primary : Constants.inkFaint
            font.pixelSize: 11
            text: ring.loose ? qsTr("沒有外鍵的表") : index === 0 ? qsTr("第 1 層:不參照別人,被下面的表依賴")
                                                                  : qsTr("第 %1 層:參照上面的表").arg(index + 1)
        }
    }

    // 名稱:貼在每塊板子的下面;選了一張表時,只留它和有外鍵關係的表
    Repeater {
        model: Math.min(graph.tables.length, 150)
        delegate: Rectangle {
            required property int index
            readonly property var table: graph.tables[index] || ({ "name": "", "columns": [] })
            readonly property bool chosen: index === graph.pickedIndex
            readonly property vector3d at: {
                var bump = graph.rev
                if (!graph.visible || view.width <= 0)
                    return Qt.vector3d(0, 0, -1)
                return view.mapFrom3DScene(spin.mapPositionToScene(graph.points[index] || Qt.vector3d(0, 0, 0)))
            }
            objectName: "tableLabel"
            visible: at.z > 0 && graph.labelShown[index] === true
            x: Math.round(at.x - width / 2)
            y: Math.round(at.y + 14)
            width: label.implicitWidth + 16
            height: 22
            radius: 11
            color: chosen ? Constants.tint(Constants.primary, 0.25) : Constants.alpha(Constants.glassInk, 0.78)
            border.width: chosen ? 1 : 0
            border.color: Constants.primary
            Txt {
                id: label
                anchors.centerIn: parent
                text: parent.table.name + (parent.chosen ? Constants.plural(qsTr(" · %1 欄").arg(parent.table.columns.length)) : "")
                font.family: Constants.codeFamily
                font.pixelSize: 11
                color: parent.chosen ? Constants.ink : Constants.inkMuted
            }
        }
    }

    HoverHandler {
        id: pointer
        // 滑鼠移到哪一塊,就知道是哪一張表
        onPointChanged: {
            wake.pokeAt(point.position)
            if (!hovered || rotate.active) {
                graph.hoverIndex = -1
                return
            }
            var hit = view.pick(point.position.x, point.position.y)
            var name = hit.objectHit ? hit.objectHit.objectName : ""
            graph.hoverIndex = name !== "" && graph.indexOf[name] !== undefined ? graph.indexOf[name] : -1
        }
        onHoveredChanged: if (!hovered) graph.hoverIndex = -1
    }
    // 滑鼠指著的那一張表:表名、欄位數、有沒有主鍵
    Rectangle {
        readonly property var table: graph.hoverIndex >= 0 ? graph.tables[graph.hoverIndex] : null
        visible: table !== null && table !== undefined
        x: Math.min(graph.width - width - 8, pointer.point.position.x + 16)
        y: Math.max(8, pointer.point.position.y - height - 10)
        z: 40
        width: tip.implicitWidth + 20
        height: tip.implicitHeight + 12
        radius: 8
        color: Constants.alpha(Constants.panelInk, 0.94)
        border.width: 1
        border.color: Constants.primary
        Txt {
            id: tip
            anchors.centerIn: parent
            text: parent.table ? parent.table.name + "\n" + Constants.plural(qsTr("%1 個欄位").arg(parent.table.columns.length))
                                 + (parent.table.hasPk === false ? qsTr(",沒有主鍵") : "") : ""
            font.pixelSize: Constants.sizeSmall
        }
    }
    // 表很多時,名稱預設只標重要的;這個按鈕可以全部標出來
    ActionButton {
        id: namesButton
        glyph: Constants.icoNames
        visible: graph.tables.length > 60
        anchors.right: parent.right
        anchors.rightMargin: 14
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 14
        z: 40
        text: graph.allNames ? qsTr("只標重要的名稱") : Constants.plural(qsTr("標出全部名稱(%1 張)").arg(Math.min(graph.tables.length, 150)))
        onClicked: graph.allNames = !graph.allNames
    }
    DragHandler {
        id: rotate
        target: null
        property real startYaw: 0
        property real startPitch: 0
        onActiveChanged: if (active) { startYaw = graph.yaw; startPitch = graph.pitch; wake.poke() }
        onTranslationChanged: {
            wake.poke()
            graph.yaw = (startYaw + translation.x * 0.4) % 360
            graph.pitch = Math.max(-80, Math.min(80, startPitch - translation.y * 0.3))
        }
    }
    WheelHandler {
        onWheel: function (event) { wake.poke(); graph.zoom = Math.max(0.45, Math.min(2.2, graph.zoom * (event.angleDelta.y > 0 ? 0.9 : 1.1))) }
    }
    TapHandler {
        onTapped: function (point) {
            var hit = view.pick(point.position.x, point.position.y)
            graph.chosen(hit.objectHit ? hit.objectHit.objectName : "")
        }
    }

    // 圖例
    Row {
        anchors.right: parent.right
        anchors.rightMargin: 16
        anchors.top: parent.top
        anchors.topMargin: 12
        spacing: 14
        Repeater {
            model: [{ "c": Constants.tableBase, "t": qsTr("被依賴的基礎表") }, { "c": Constants.tablePlain, "t": qsTr("一般的表") },
                    { "c": Constants.high, "t": qsTr("沒有主鍵") }, { "c": Constants.primary, "t": qsTr("選到的表") }]
            delegate: Row {
                required property var modelData
                spacing: 5
                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 12; height: 8; radius: 2; color: modelData.c }
                Txt { anchors.verticalCenter: parent.verticalCenter; text: modelData.t; font.pixelSize: 11; color: Constants.inkMuted }
            }
        }
    }
    Txt {
        id: hintText
        anchors.left: parent.left
        anchors.leftMargin: 16
        anchors.right: parent.right
        anchors.rightMargin: namesButton.visible ? namesButton.width + 30 : 16      // 不要跑到右下角的按鈕底下(R5-1)
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 12
        objectName: "schemaHint"
        wrapMode: Text.WordWrap
        color: Constants.inkFaint
        font.pixelSize: 11
        text: qsTr("箭頭與光點的方向:從「有外鍵的表」指向「被它參照的表」,所以一律由下往上。越上層越是大家依賴的基礎資料;板子越厚欄位越多。拖曳旋轉,滾輪縮放,點一塊板子看那張表。")
    }
}
