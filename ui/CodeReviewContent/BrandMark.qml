import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import CodeReview
import CodeReviewBackend

// 側欄的標誌:和圖示、啟動畫面同一顆晶體,背景透明。
// 動畫是事先算好的(tools/make_mark.py 把 tools/MarkScene.qml 的 3D 晶體一格一格存成 images/mark_atlas.png),
// 這裡用著色器在「繪圖執行緒」上播放:載入大型專案、主執行緒很忙的時候,晶體照樣轉,不會停住。
// 晶體的面是半透明的深藍玻璃,稜線發光,裡面一顆會呼吸的核心,外面三顆小水晶在它周圍遊走(沒有線連著,路線不重複)。
//
// 它同時是整個程式的「狀態燈」,用顏色和動作告訴你程式現在在做什麼(Argus 是百眼巨人,這顆晶體就是它的眼睛):
//   青色、靜止        待命。程式沒有在做事時晶體不轉,只有光暈輕輕地呼吸。
//   白光、扭一下      收到你的操作(按下任何一個按鈕)。
//   金色、轉得比較快  正在運算(檢測、AI 複核、實測…),算多久就轉多久;轉軸倒得更多、晃得更快。
//   閃一次評級的顏色  算完了。檢測完成時是這個專案的評級色(A 綠到 E 紅),其他運算是綠色。
// 滑鼠移上去會用文字說明現在的狀態。系統設定成減少動態時不轉、不閃,只換顏色。
Item {
    id: mark

    implicitWidth: 36
    implicitHeight: 36
    readonly property bool moving: visible && !Backend.reduceMotion

    property real breath: 0

    // ---- 運算中:金色、持續快轉。轉速與亮度是連續變化的值,所以是「加速、變亮」,不是換一個動畫 ----
    readonly property bool busy: Backend.busyMark === true || Backend.opening !== ""

    property real glow: busy ? 1 : 0

    Behavior on glow { NumberAnimation { duration: 500; easing.type: Easing.InOutCubic } }
    // 轉動、陀螺般的晃動與上下浮動都已經算進動畫圖裡(tools/MarkScene.qml);這裡只決定播多快、染什麼顏色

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
    Connections {
        target: Backend
        function onPoked() {
            if (Backend.reduceMotion)
                return
            poke.restart()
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
    onBusyChanged: {
        if (busy)
            return
        var letter = Backend.state === "results" && Backend.grade ? (Backend.grade.letter || "") : ""
        settleTone = Backend.state === "error" ? Constants.critical : letter !== "" ? Constants.gradeColor(letter) : Constants.ok
        finished.restart()
    }

    // ---- 現在的光是什麼顏色:青(待命)→ 金(運算)→ 結果的顏色(算完)→ 白(收到操作,蓋過其他的)----
    function blend(a, b, k) {
        return Qt.rgba(a.r + (b.r - a.r) * k, a.g + (b.g - a.g) * k, a.b + (b.b - a.b) * k, 1)
    }
    readonly property color idleTone: Constants.primary
    readonly property color busyTone: Constants.busyGold
    readonly property color tone: blend(blend(blend(idleTone, busyTone, glow), settleTone, settle), Constants.alpha(Constants.white, 1), flash)
    readonly property real power: Math.min(1, Math.max(glow, settle * 0.9, flash))      // 亮多少

    readonly property string stateText: busy ? qsTr("正在運算") : settle > 0.3 ? qsTr("算完了") : qsTr("待命")
    HoverHandler { id: hover }
    ToolTip.visible: hover.hovered
    ToolTip.delay: 500
    ToolTip.text: qsTr("%1。青色是待命,按按鈕時閃白光,運算時金色快轉,算完閃一次結果的顏色。").arg(stateText)
    SequentialAnimation on breath {
        // 光暈的亮度是 power 乘上去的:待命時 power 是 0,呼吸看不到,就不要讓整個視窗每一格重畫(R5-1)
        loops: Animation.Infinite; running: mark.moving && mark.power > 0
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
        opacity: Math.min(1, 0.45 * mark.power + 0.15 * mark.breath * mark.power)
        ShapePath {
            strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: halo.width / 2; centerY: halo.height / 2; focalX: halo.width / 2; focalY: halo.height / 2
                centerRadius: halo.width / 2
                GradientStop { position: 0.0; color: Qt.rgba(mark.tone.r, mark.tone.g, mark.tone.b, 0.4 + 0.5 * mark.power) }
                GradientStop { position: 0.45; color: Qt.rgba(mark.tone.r, mark.tone.g, mark.tone.b, 0.13 + 0.3 * mark.power) }
                GradientStop { position: 1.0; color: "transparent" }
            }
            PathRectangle { width: halo.width; height: halo.height }
        }
    }
    // 事先算好的動畫:216 格(18 欄 × 12 列),待命時 18 秒播一輪(剛好轉一圈),運算時大約 2 秒一輪。
    // 每一格的畫框是晶體的 1.6 倍(外圈留給光暈與繞著它的小水晶),所以顯示的大小也是 1.6 倍、置中
    ShaderEffect {
        id: crystal
        readonly property int framesCount: 216
        property real frame: 0
        property real cols: 18
        property real rows: 12
        property real count: framesCount
        property real glow: mark.power
        property color tint: mark.tone
        property variant atlas: Image { source: "images/mark_atlas.png"; smooth: true; mipmap: true; visible: false }
        anchors.centerIn: parent
        width: parent.width * 1.6
        height: parent.height * 1.6
        scale: 1 + 0.12 * mark.pop
        rotation: mark.kick * 0.25
        fragmentShader: "shaders/mark.frag.qsb"
    }
    // 播放:UniformAnimator 在繪圖執行緒上推進 frame,主執行緒停住也不受影響。
    // 換速度(待命 ↔ 運算)時,從現在播到的那一格接著播,不會跳
    UniformAnimator {
        id: play
        target: crystal
        uniform: "frame"
        loops: Animation.Infinite
    }
    // 停下來:運算結束時不是一下子定住,而是在一秒多裡慢慢減速、停在某一格
    UniformAnimator {
        id: coast
        target: crystal
        uniform: "frame"
        duration: 1400
        easing.type: Easing.OutCubic
    }
    function restartPlay() {
        var from = crystal.frame % crystal.framesCount
        play.stop()
        coast.stop()
        if (!mark.moving)
            return
        if (!mark.busy) {
            // 待命:不轉(使用者說進到專案之後還一直轉,看起來像還在忙)。剛算完的話慢慢停下來
            if (play.duration > 0 && play.duration < 18000) {
                coast.from = from
                coast.to = from + 10
                coast.start()
            }
            return
        }
        play.from = from
        play.to = from + crystal.framesCount
        play.duration = 18000 * 20 / mark.target                 // 運算時每秒 170 度,大約 2 秒一輪
        play.start()
    }
    readonly property real target: busy ? 170 : 20
    onTargetChanged: restartPlay()
    onMovingChanged: restartPlay()
    Component.onCompleted: restartPlay()
}
