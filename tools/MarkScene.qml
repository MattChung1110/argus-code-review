// 側欄標誌的「原稿」(tools/MarkScene.qml):即時算的 3D 晶體。程式裡不直接用它(3D 要在主執行緒更新,程式忙的時候會卡住),
// 而是用 tools/make_mark.py 把它一格一格算成圖(ui/CodeReviewContent/images/mark_atlas.png,透過 mark_frame.qml),
// 側欄再用著色器在繪圖執行緒上播放,程式再忙也不會停。改設計就改這個檔案,再重跑 make_mark.py。
import QtQuick
import QtQuick.Controls
import QtQuick3D
import QtQuick3D.Helpers
import QtQuick.Shapes
import CodeReview

// 側欄的標誌:和圖示、啟動畫面同一顆晶體,即時算的 3D,背景透明。
// 晶體的面是半透明的深藍玻璃,稜線發光,裡面一顆會呼吸的核心,外面三顆小水晶在它周圍遊走(沒有線連著,路線不重複)。
//
// 它同時是整個程式的「狀態燈」,用顏色和動作告訴你程式現在在做什麼(Argus 是百眼巨人,這顆晶體就是它的眼睛):
//   青色、慢慢轉      待命。轉軸像陀螺一樣輕輕畫圈,整顆上下浮動,不是站著原地轉。
//   白光、扭一下      收到你的操作(按下任何一個按鈕)。
//   金色、轉得比較快  正在運算(檢測、AI 複核、實測…),算多久就轉多久;轉軸倒得更多、晃得更快。
//   閃一次評級的顏色  算完了。檢測完成時是這個專案的評級色(A 綠到 E 紅),其他運算是綠色。
// 滑鼠移上去會用文字說明現在的狀態。系統設定成減少動態時不轉、不閃,只換顏色。
Item {
    id: mark

    implicitWidth: 36
    implicitHeight: 36
    readonly property bool moving: visible
    property real turn: 0
    property real breath: 0

    // ---- 運算中:金色、持續快轉。轉速與亮度是連續變化的值,所以是「加速、變亮」,不是換一個動畫 ----
    property bool busy: false
    property real speed: busy ? 170 : 20                 // 每秒轉幾度(平常 18 秒一圈,運算時大約 2 秒一圈:看得出在忙,但不會眼花)
    property real glow: busy ? 1 : 0
    Behavior on speed { NumberAnimation { duration: 700; easing.type: Easing.InOutCubic } }
    Behavior on glow { NumberAnimation { duration: 500; easing.type: Easing.InOutCubic } }
    // 不只是站著原地轉:晶體像陀螺一樣,轉軸自己也在慢慢畫圈(進動),整顆還會上下浮動。
    // sway 是一直往前走的時間;tilt 與 lean 是轉軸往前後、左右倒多少,用兩個不同的週期,所以軌跡不會很快重複。
    // 運算時倒得更多、晃得更快,看起來是在「用力想」;待命時只是輕輕地晃
    property real sway: 0
    readonly property real swing: 9 + 13 * glow                       // 轉軸最多倒幾度
    readonly property real tilt: swing * Math.sin(sway * (0.55 + 0.9 * glow))
    readonly property real lean: swing * 0.8 * Math.sin(sway * (0.37 + 0.6 * glow) + 1.3)
    readonly property real bob: (1.5 + 1.5 * glow) * Math.sin(sway * 0.9)     // 上下浮動幾個單位
    property bool manual: false                          // 由 make_mark.py 一格一格設定 turn 與 sway
    FrameAnimation {
        running: mark.moving && !mark.manual
        onTriggered: {
            mark.turn = (mark.turn + frameTime * mark.speed) % 3600
            mark.sway += frameTime
        }
    }

    // ---- 按下按鈕:白光閃一下,晶體很快地扭過去再彈回來,同時稍微脹大 ----
    property real flash: 0                               // 白光的強度
    property real kick: 0                                // 多扭的角度
    property real pop: 0                                 // 脹大的程度
    ParallelAnimation {
        id: poke
        SequentialAnimation {
            NumberAnimation { target: mark; property: "flash"; to: 1; duration: 70; easing.type: Easing.OutCubic }
            NumberAnimation { target: mark; property: "flash"; to: 0; duration: 430; easing.type: Easing.OutCubic }
        }
        SequentialAnimation {
            NumberAnimation { target: mark; property: "kick"; to: 95; duration: 120; easing.type: Easing.OutCubic }
            NumberAnimation { target: mark; property: "kick"; to: -28; duration: 150; easing.type: Easing.InOutSine }
            NumberAnimation { target: mark; property: "kick"; to: 0; duration: 230; easing.type: Easing.OutBack }
        }
        SequentialAnimation {
            NumberAnimation { target: mark; property: "pop"; to: 1; duration: 90; easing.type: Easing.OutCubic }
            NumberAnimation { target: mark; property: "pop"; to: 0; duration: 380; easing.type: Easing.OutCubic }
        }
    }

    // ---- 算完:閃一次結果的顏色 ----
    property real settle: 0
    property color settleTone: Constants.ok
    SequentialAnimation {
        id: finished
        NumberAnimation { target: mark; property: "settle"; to: 1; duration: 160; easing.type: Easing.OutCubic }
        PauseAnimation { duration: 500 }
        NumberAnimation { target: mark; property: "settle"; to: 0; duration: 900; easing.type: Easing.InOutSine }
    }

    // ---- 現在的光是什麼顏色:青(待命)→ 金(運算)→ 結果的顏色(算完)→ 白(收到操作,蓋過其他的)----
    function blend(a, b, k) {
        return Qt.rgba(a.r + (b.r - a.r) * k, a.g + (b.g - a.g) * k, a.b + (b.b - a.b) * k, 1)
    }
    readonly property color idleTone: "#4FD8EB"
    readonly property color busyTone: "#FFC53D"
    readonly property color tone: blend(blend(blend(idleTone, busyTone, glow), settleTone, settle), Qt.rgba(1, 1, 1, 1), flash)
    readonly property real power: Math.min(1, Math.max(glow, settle * 0.9, flash))      // 亮多少

    readonly property string stateText: busy ? qsTr("正在運算") : settle > 0.3 ? qsTr("算完了") : qsTr("待命")
    HoverHandler { id: hover }
    ToolTip.visible: hover.hovered
    ToolTip.delay: 500
    ToolTip.text: qsTr("%1。青色是待命,按按鈕時閃白光,運算時金色快轉,算完閃一次結果的顏色。").arg(stateText)
    SequentialAnimation on breath {
        loops: Animation.Infinite; running: mark.moving
        NumberAnimation { from: 0; to: 1; duration: 1600; easing.type: Easing.InOutSine }
        NumberAnimation { from: 1; to: 0; duration: 1600; easing.type: Easing.InOutSine }
    }

    // 八面體:6 個頂點、8 個面,每個面自己的法向量(平面著色,稜角才清楚)
    readonly property var octa: {
        var v = [Qt.vector3d(0, 1.25, 0), Qt.vector3d(0, -1.25, 0), Qt.vector3d(1, 0, 0), Qt.vector3d(-1, 0, 0), Qt.vector3d(0, 0, 1), Qt.vector3d(0, 0, -1)]
        var faces = [[0, 4, 2], [0, 2, 5], [0, 5, 3], [0, 3, 4], [1, 2, 4], [1, 5, 2], [1, 3, 5], [1, 4, 3]]
        var positions = [], normals = [], indexes = [], edges = []
        for (var f = 0; f < faces.length; f++) {
            var a = v[faces[f][0]], b = v[faces[f][1]], c = v[faces[f][2]]
            var n = b.minus(a).crossProduct(c.minus(a)).normalized()
            for (var k = 0; k < 3; k++) {
                positions.push(v[faces[f][k]]); normals.push(n); indexes.push(f * 3 + k)
            }
        }
        var pairs = [[0, 2], [0, 3], [0, 4], [0, 5], [1, 2], [1, 3], [1, 4], [1, 5], [2, 4], [4, 3], [3, 5], [5, 2]]
        for (var e = 0; e < pairs.length; e++) {
            edges.push(v[pairs[e][0]]); edges.push(v[pairs[e][1]])
        }
        return { "positions": positions, "normals": normals, "indexes": indexes, "edges": edges }
    }

    // 晶體後面一團很淡的青光,會跟著核心一起呼吸(背景仍然是透明的)
    Shape {
        id: halo
        anchors.centerIn: parent
        width: parent.width * (1.3 + 0.75 * mark.power + 0.25 * mark.pop)
        height: width
        opacity: Math.min(1, 0.55 + 0.25 * mark.breath + 0.45 * mark.power)
        ShapePath {
            strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: halo.width / 2; centerY: halo.height / 2; focalX: halo.width / 2; focalY: halo.height / 2
                centerRadius: halo.width / 2
                GradientStop { position: 0.0; color: Qt.rgba(mark.tone.r, mark.tone.g, mark.tone.b, 0.4 + 0.5 * mark.power) }
                GradientStop { position: 0.45; color: Qt.rgba(mark.tone.r, mark.tone.g, mark.tone.b, 0.13 + 0.3 * mark.power) }
                GradientStop { position: 1.0; color: "#00000000" }
            }
            PathRectangle { width: halo.width; height: halo.height }
        }
    }
    View3D {
        anchors.fill: parent
        // 畫得比顯示的大一點再縮小,邊緣才不會有鋸齒
        renderMode: View3D.Offscreen
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.SSAA
            antialiasingQuality: SceneEnvironment.VeryHigh
        }
        PerspectiveCamera { z: 560; fieldOfView: 30 }
        DirectionalLight { eulerRotation: Qt.vector3d(-35, 40, 0); brightness: 2.6; color: "#FFF3E6" }
        DirectionalLight { eulerRotation: Qt.vector3d(20, -150, 0); brightness: 1.6; color: "#5FD8FF" }

        Node {
            scale: Qt.vector3d(98 + 12 * mark.pop, 98 + 12 * mark.pop, 98 + 12 * mark.pop)
            y: mark.bob * 6
            eulerRotation: Qt.vector3d(14 + mark.tilt + mark.kick * 0.25, mark.turn + mark.kick, mark.lean + mark.kick * 0.2)

            Model {
                source: "#Sphere"
                scale: Qt.vector3d(0.0038 + 0.002 * mark.glow, 0.0038 + 0.002 * mark.glow, 0.0038 + 0.002 * mark.glow)
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: mark.power > 0.05 ? mark.blend(Qt.rgba(1, 1, 1, 1), mark.tone, 0.45)
                                                 : Qt.rgba(0.75 + 0.25 * mark.breath, 0.95, 1, 1)
                }
            }
            Model {
                geometry: ProceduralMesh { positions: mark.octa.positions; normals: mark.octa.normals; indexes: mark.octa.indexes }
                materials: PrincipledMaterial {
                    baseColor: "#3F82EA"
                    metalness: 0.35
                    roughness: 0.12
                    specularAmount: 1
                    opacity: 0.72
                    alphaMode: PrincipledMaterial.Blend
                    cullMode: Material.NoCulling
                    // 平常是深藍自己的微光;有狀態時整顆染上那個狀態的顏色
                    emissiveFactor: Qt.vector3d(0.10 + (mark.tone.r - 0.10) * mark.power, 0.26 + (mark.tone.g - 0.26) * mark.power,
                                                0.5 + (mark.tone.b - 0.5) * mark.power)
                }
            }
            Model {
                geometry: ProceduralMesh { primitiveMode: ProceduralMesh.Lines; positions: mark.octa.edges }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: mark.blend(Qt.rgba(0.894, 0.988, 1, 1), mark.tone, 0.6 * mark.power)      // 稜線跟著染色
                }
            }
        }
        // 三顆小水晶,沒有線連著,各自在自己的軌道上繞:速度、方向、傾斜都不一樣,半徑還會一呼一吸。
        // 和圖示、啟動畫面是同一個設計(tools/brand_scene.qml)
        Repeater3D {
            model: [{ "r": 172, "tilt": 66, "phase": 0, "rate": -1.6, "spin": 2.3, "size": 24, "hot": false },
                    { "r": 192, "tilt": -52, "phase": 130, "rate": 1.1, "spin": -3.1, "size": 21, "hot": true },
                    { "r": 160, "tilt": 18, "phase": 250, "rate": -2.3, "spin": 1.7, "size": 19, "hot": false }]
            delegate: Node {
                id: orbit
                required property var modelData
                required property int index
                // 遊走:前進的角度忽快忽慢(有時倒退一小段),離中間忽遠忽近,高度上下飄,軌道的傾斜也在變。
                // 每一項是幾個快慢不成整數比的起伏疊起來,所以路線不會重複;三顆的相位都不一樣。
                readonly property real seed: index * 2.399 + 0.7
                readonly property real drift: 46 * Math.sin(mark.sway * 0.31 + seed) + 27 * Math.sin(mark.sway * 0.73 + seed * 1.7)
                                              + 13 * Math.sin(mark.sway * 1.37 + seed * 0.6)
                eulerRotation: Qt.vector3d(modelData.tilt + mark.lean * 1.2 + 24 * Math.sin(mark.sway * 0.23 + seed * 1.3),
                                           mark.turn * modelData.rate + modelData.phase + drift,
                                           mark.tilt * 0.8 + 18 * Math.sin(mark.sway * 0.41 + seed * 2.1))
                Node {
                    readonly property real size: modelData.size * (1 + 0.35 * mark.glow + 0.3 * mark.pop)
                    position: Qt.vector3d(modelData.r + 30 * Math.sin(mark.sway * 0.53 + orbit.seed) + 18 * Math.sin(mark.sway * 1.19 + orbit.seed * 1.9)
                                          + 9 * Math.sin(mark.sway * 2.3 + orbit.seed * 0.8),
                                          30 * Math.sin(mark.sway * 0.47 + orbit.seed * 1.4) + 16 * Math.sin(mark.sway * 1.61 + orbit.seed * 0.5), 0)
                    scale: Qt.vector3d(size, size, size)
                    eulerRotation: Qt.vector3d(20, mark.turn * modelData.spin, 12)
                    Model {
                        geometry: ProceduralMesh { positions: mark.octa.positions; normals: mark.octa.normals; indexes: mark.octa.indexes }
                        materials: PrincipledMaterial {
                            lighting: PrincipledMaterial.NoLighting
                            baseColor: modelData.hot ? "#FFB066" : mark.blend(Qt.rgba(0.56, 0.84, 1, 1), mark.tone, 0.5 * mark.power)
                            opacity: 0.85
                            alphaMode: PrincipledMaterial.Blend
                            cullMode: Material.NoCulling
                        }
                    }
                    Model {
                        geometry: ProceduralMesh { primitiveMode: ProceduralMesh.Lines; positions: mark.octa.edges }
                        materials: PrincipledMaterial {
                            lighting: PrincipledMaterial.NoLighting
                            baseColor: modelData.hot ? "#FFE2BF" : "#F2FDFF"
                        }
                    }
                }
            }
        }
    }
}
