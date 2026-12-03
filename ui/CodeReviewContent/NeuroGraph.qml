import QtQuick
import QtQuick.Controls
import QtQuick3D
import QtQuick3D.Helpers
import QtQuick.Shapes
import CodeReview
import CodeReviewBackend

// 立體網狀圖:整個專案畫成一顆半透明、發光的球。檢測中與查閱結果都用這一張。
//
// 怎麼讀:
//   節點 = 檔案。位置與顏色都代表「有多少檔案依賴它」:
//     沒有人依賴的在最外層球面,有人依賴的在裡面那層,很多檔案依賴的核心在球心;
//     顏色從靛藍(沒有人依賴)經過青色到近白(最多檔案依賴),左下角有對照條。
//   光暈 = 這個檔案有問題。光暈的顏色是最嚴重的問題;沒有光暈就是沒有問題。
//   只有真的檔案才有節點。同一層相鄰的節點有細線相連(看得出層次);真正的匯入關係是穿過球內的線,
//   循環依賴是桃紅色,依賴到高風險檔案是橘色。
//   mode 換成 category 或 severity 時,節點移動到各自的群,連線保持不斷(「問題集中在哪」)。
//
// 操作:左鍵拖曳旋轉,中鍵拖曳平移,滾輪縮放,點節點選取。左上角可以搜尋與篩選。
// follow: true 時是「正在處理」視角:鏡頭跟著正在檢查的節點,只亮它和跟它有關的節點,其餘變暗。
//
// 流暢度:所有的線合成幾個幾何體一次畫出來(不是一條線一個物件),節點移動時只重算位置。
// Windows 關閉動畫效果時,旋轉、流動的訊號與光暈的明暗全部停止。
Item {
    id: graph
    objectName: "neuroGraph"

    property string mode: "structure"            // structure / category / severity
    property bool tools: true                    // 顯示搜尋、篩選與排法切換
    property bool follow: false                  // 跟著正在檢查的節點
    // 嵌在別的畫面裡時(檢測畫面把標題列與小視窗疊在圖上):上面與右邊留位置、鎖定按鈕由外面提供、圖例預設收起
    property int topInset: 0
    property int rightInset: 0
    property bool showTrackButton: true
    property bool legendOpen: true
    property bool compact: false                 // 縮成小視窗:不顯示圖例、群的名稱與說明,只留圖
    readonly property bool scanning: Backend.state === "scanning"
    // 動畫(旋轉、脈動、流動的光點)只在醒著的時候跑:停手幾秒後睡著,畫面不再一直重畫;檢測中一直醒著(R5-1)
    readonly property bool alive: visible && !Backend.reduceMotion && (wake.awake || scanning)
    IdleWake { id: wake }
    function poke() { wake.poke() }
    onVisibleChanged: if (visible) wake.poke()
    onModeChanged: wake.poke()
    onFilterTextChanged: wake.poke()
    onFilterKindChanged: wake.poke()
    onZoomChanged: wake.poke()
    onPanChanged: wake.poke()
    // 直接畫進畫面:先畫到另一張圖再貼上的方式,有時會整片空白一格(閃一下;檢測畫面與架構圖都遇過)。
    // 這種畫法沒有發光效果,連線調亮一點補回來(lineBoost)
    // 檢測中、剛開專案背景還在算專案大小時,才直接畫進畫面(那時候先畫到另一張圖再貼上的方式會偶爾空白一格);
    // 平常維持原本的畫法,保留發光效果。
    // 外面套了遮罩(layer)的地方(檢測畫面右上角的小視窗)要設成 false
    property bool inline: Backend.state === "scanning" || Backend.previewBusy === true || Backend.opening !== ""
    readonly property real lineBoost: inline ? 1.6 : 1

    readonly property real unit: 100
    readonly property var points: Backend.neuroPoints
    readonly property var info: Backend.neuroIndex
    readonly property var edges: Backend.neuroEdges
    // 後端的大清單只讀一次(R10-1):每寫一次 Backend.xxx 就把整份清單從 Python 轉成一份新的 JavaScript 陣列。
    // 原本 levelsOf() 每個光暈都讀一次 neuroLevels(220 個有問題的檔案 = 220 份),函式節點的清單一次讀四份,
    // 節點移動的每一格都再讀一次 neuroDataPairs:切到 3D 時停住,記憶體也多出好幾份一樣的東西
    readonly property var levelList: Backend.neuroLevels || []
    readonly property var symbolRows: Backend.neuroSymbols || []
    readonly property var callRows: Backend.neuroCalls || []
    readonly property var dataPairList: Backend.neuroDataPairs || []
    readonly property var meshRows: Backend.neuroMesh || ({})
    // 正在檢查的節點。檢測時一秒會換幾十個檔案,有些項目還不是檔案(沒有對應的節點);
    // 如果畫面直接跟著換,節點、鏡頭與連線每一格都在跳,整張圖看起來一閃一閃。
    // 所以這裡把它「穩住」:每個節點至少停留 focusHoldMs,中間換過的只取最後一個;沒有對應節點時留在原本那一個
    readonly property int liveFocus: scanning ? Backend.neuroFocus : -1
    property int focusIndex: -1
    property int focusHoldMs: 700
    function takeFocus() {
        if (!scanning) { focusIndex = -1; focusHold.stop(); return }
        if (liveFocus < 0 || liveFocus === focusIndex || focusHold.running)
            return
        focusIndex = liveFocus
        focusHold.restart()
    }
    onLiveFocusChanged: takeFocus()
    onScanningChanged: takeFocus()
    Timer { id: focusHold; interval: graph.focusHoldMs; onTriggered: graph.takeFocus() }
    // 目前要強調哪一個節點的連線:跟隨視角是正在檢查的,一般視角是選取的
    // 鎖定檢測中:大圖也只亮正在檢查的節點和跟它有關的節點與線(等於自動選到正在檢查的那一個)
    property bool track: false
    readonly property int centre: follow || (track && scanning && focusIndex >= 0) ? focusIndex : picked

    // 目前這種排法佔多大(離中心最遠的節點)。鏡頭距離跟著它,換排法時圖都剛好填滿畫面
    property real reach: 400
    Behavior on reach {
        enabled: graph.built                       // 剛建立時直接到位,不用每一格重算全部的線(R10-1)
        NumberAnimation {
            duration: Backend.reduceMotion ? 0 : 900
            easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
        }
    }

    // ---- 節點的移動:換排法、或檢測到依賴關係之後位置重排時,所有節點從現在的位置移到新位置 ----
    readonly property string layoutMode: scanning ? "structure" : mode
    property var fromPts: []
    property var toPts: []
    property real t: 1
    function slotOf(name) { return name === "category" ? 1 : name === "severity" ? 2 : 0 }
    function retarget() {
        var slot = slotOf(layoutMode) * 3, next = [], far = 0
        for (var i = 0; i < points.length; i++) {
            var x = points[i][slot] * unit, y = points[i][slot + 1] * unit, z = points[i][slot + 2] * unit
            next.push([x, y, z])
            far = Math.max(far, Math.sqrt(x * x + y * y + z * z))
        }
        reach = Math.max(260, layoutMode === "structure" ? Backend.neuroShell * unit * 1.1 : far * 1.08)
        if (next.length !== toPts.length || Backend.reduceMotion) {
            travel.stop()
            fromPts = next
            toPts = next
            t = 1
            return
        }
        var now = [], k = t
        for (var n = 0; n < next.length; n++) {
            var a = fromPts[n], b = toPts[n]
            now.push([a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k])
        }
        travel.stop()
        fromPts = now
        toPts = next
        t = 0
        travel.restart()
    }
    onPointsChanged: retarget()
    Component.onCompleted: retarget()
    onLayoutModeChanged: {
        picked = -1
        focusPoint = Qt.vector3d(0, 0, 0)
        pan = Qt.vector3d(0, 0, 0)
        retarget()
        var tiltTo = layoutMode === "structure" ? Qt.vector3d(-14, 0, 0) : Qt.vector3d(-56, 0, 0)
        if (Backend.reduceMotion) {
            pivot.eulerRotation = tiltTo
        } else {
            tilt.from = pivot.eulerRotation
            tilt.to = tiltTo
            tilt.restart()
        }
    }
    Vector3dAnimation {
        id: tilt
        target: pivot; property: "eulerRotation"; duration: 900
        easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
    }
    NumberAnimation {
        id: travel
        target: graph; property: "t"; to: 1; duration: 1400
        easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
    }
    // 散開的程度:1 是原本的大小,越大節點之間離得越遠(線才分得開)
    property alias spread: sharedView.spread
    QtObject {
        id: sharedView
        property real spread: Constants.graphSpread
        onSpreadChanged: if (Constants.graphSpread !== spread) Constants.graphSpread = spread
    }
    // 「正在處理」的小視窗不散開:它本來就只看一個節點和它的鄰居
    readonly property real spreadNow: follow ? 1 : spread
    // 散開之後整張圖有多大(相對於不散開)
    readonly property real extent: 1 + 0.5 * (spreadNow - 1)
    // 鏡頭退多遠。標準的 5 倍剛好把整張圖放進畫面;再往上拉,圖會長出畫面外(用滾輪縮放、拖曳移動去看)
    readonly property real eye: follow ? 1 : Math.sqrt(3 * extent)
    // 節點放大的倍數:鏡頭退多遠就放大多少,所以不管散開幾倍,節點在畫面上都一樣大,變的只有節點之間的距離
    readonly property real nodeScale: eye
    // 選了檔案之後,可以只把那個檔案裡的函式再散開:{節點編號: 倍數}
    property var fileSpread: ({})
    function setFileSpread(i, value) {
        var copy = {}
        for (var key in fileSpread)
            copy[key] = fileSpread[key]
        copy[i] = value
        fileSpread = copy
        spreadIdle = false
        spreadPause.restart()
    }
    // 拉桿拉動的途中不重算函式節點(幾千個小節點每一格都重算會卡);停下來 0.18 秒後才算
    property bool spreadIdle: true
    onSpreadChanged: { spreadIdle = false; spreadPause.restart() }
    Timer { id: spreadPause; interval: 180; onTriggered: graph.spreadIdle = true }
    readonly property bool settled: t >= 1 && spreadIdle
    // 散開不是整張圖等比例放大(那樣和拉近鏡頭沒有差別):越靠近中心的節點往外推得越多,
    // 擠在球心的那一團被攤開,外圍的節點幾乎不動,所以線之間的空隙變大,而整張圖仍然在畫面裡。
    function warp(x, y, z) {
        var s = spreadNow
        if (s <= 1.001)
            return Qt.vector3d(x, y, z)
        var r = Math.sqrt(x * x + y * y + z * z)
        if (r < 0.0001)
            return Qt.vector3d(x, y, z)
        var k = Math.pow(Math.min(1, r / reach), 1 / Math.min(s, 3)) * reach * extent / r
        return Qt.vector3d(x * k, y * k, z * k)
    }
    function pointAt(i) {
        var a = fromPts[i], b = toPts[i]
        if (!a || !b)
            return Qt.vector3d(0, 0, 0)
        var k = t
        return warp(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)
    }

    // ---- 節點的大小與顯示(節點本身與光暈共用)----
    function isShell(i) { return cellsOn && cellCounts[i] !== undefined }
    function acrossOf(i) {
        var node = info[i]
        if (!node)
            return 0
        return node.size * 0.62 * Math.max(1, Math.min(2.2, reach / 420)) * nodeScale
               * (isShell(i) ? 1.9 * Math.min(2.6, 1 + 0.07 * (spreadNow - 1)) * (fileSpread[i] || 1) : 1)
    }
    function nodeShown(i) {
        return (!follow || related(i)) && (pickedCell < 0 || cellFocus.files[i] === true)
    }
    // 節點登場:從小長到原本的大小,一個接一個(每個晚 6 毫秒,最多 1.2 秒)。整張圖共用一個時鐘,
    // 不是每個節點各自一組動畫(R10-1:原本 320 個節點就有 960 個動畫物件)
    readonly property int bornSpan: Math.min(info.length * 6, 1200) + Constants.arrive
    property real born: Backend.reduceMotion ? 1 : 0
    NumberAnimation on born { running: !Backend.reduceMotion; from: 0; to: 1; duration: graph.bornSpan }
    function grownOf(i) {
        if (born >= 1)
            return 1
        var k = Math.max(0, Math.min(1, (born * bornSpan - Math.min(i * 6, 1200)) / Constants.arrive))
        return 1 - Math.pow(1 - k, 3)
    }
    // 有光暈的節點(有問題的檔案;檢測中是正在檢查、有問題的):節點自己回報,攢到下一格一起更新一次
    property var flags: []
    property int flagRev: 0
    function setFlag(i, on) {
        if ((flags[i] === true) === on)
            return
        flags[i] = on
        Qt.callLater(graph.bumpFlags)
    }
    function bumpFlags() { flagRev++ }
    // 光暈的實例表:一個等級一圈,同心:低在最裡面,嚴重在最外面(見 RowInstances 的 rows)
    readonly property var haloRows: {
        var rev = flagRev, out = [], n = built ? Math.min(points.length, info.length) : 0
        for (var i = 0; i < n; i++) {
            if (flags[i] !== true || !nodeShown(i) || dimmed(i))
                continue
            var grown = grownOf(i)
            if (grown <= 0)
                continue
            var p = pointAt(i), base = acrossOf(i) * (isShell(i) ? 56 : 78) * grown
            var levels = scanning ? ["high"] : levelsOf(i, info[i].severity)
            for (var l = 0; l < levels.length; l++) {
                var rank = scanning ? 1 : Math.max(0, levelOrder.indexOf(levels[l]))
                var c = Qt.lighter(scanning ? Constants.high : severityTone(levels[l]), 1.0), w = base * (1 + 0.16 * rank)
                // 透明度:嚴重與高 0.75 到 1、其他 0.55 到 0.73(和材質的 0.75 + 0.25 * 節拍相乘)
                out.push(p.x, p.y, p.z, w, w, w, 0, 0, 0, c.r, c.g, c.b, rank >= 2 ? 1 : 0.73)
            }
        }
        return out
    }

    // ---- 顏色:依賴它的檔案越多,顏色越往右 ----
    readonly property var ramp: Constants.depRamp
    readonly property int mostUsed: {
        var top = 1
        for (var i = 0; i < info.length; i++)
            top = Math.max(top, info[i].usedBy)
        return top
    }
    function mix(a, b, k) { return Qt.rgba(a.r + (b.r - a.r) * k, a.g + (b.g - a.g) * k, a.b + (b.b - a.b) * k, 1) }
    // 0 到 1:這個檔案被依賴的程度。用對數:從 0 到 1 個依賴的差別,比從 20 到 21 個重要
    function depRank(usedBy) { return usedBy <= 0 ? 0 : Math.log(1 + usedBy) / Math.log(1 + mostUsed) }
    function depColor(usedBy) {
        var k = depRank(usedBy)
        var at = Math.min(0.9999, k) * (ramp.length - 1), i = Math.floor(at)
        return mix(Qt.color(ramp[i]), Qt.color(ramp[i + 1]), at - i)
    }
    // 在藍色的圖上,「低」用灰白色,才不會和節點本身的藍色混在一起
    readonly property color linkData: Constants.linkData
    readonly property color linkBoth: Constants.linkBoth
    readonly property var levelOrder: ["low", "medium", "high", "critical"]
    // 這個檔案有哪幾個等級的問題(由輕到重)。舊資料沒有逐級的清單時,只有最嚴重的那一級
    function levelsOf(index, worst) {
        var listed = levelList[index]
        return listed && listed.length > 0 ? listed : (worst ? [worst] : [])
    }
    function severityTone(level) { return level === "low" ? Constants.lowBright : Constants.severityColor(level) }
    // ---- 線:顯示哪幾種、顏色、數量(設定放在 Constants,總覽與架構圖共用)----
    readonly property var lineKinds: Constants.graphLineKinds
    readonly property var lineColors: Constants.graphLineColors
    function lineOn(kind) { return lineKinds[kind] !== false }
    function lineColor(kind, fallback) { return lineColors[kind] || fallback }
    readonly property bool hideRest: Constants.graphLineFocus && centre >= 0      // 只看選到的那一個的線
    readonly property int lineHidden: {
        var n = 0
        for (var k in lineKinds)
            if (lineKinds[k] === false && k !== "frame")
                n++
        return n
    }
    // 只畫最重要的幾條:兩端的檔案被依賴得越多越重要(核心檔案之間的線先留)
    readonly property var keptEdges: {
        var limit = Constants.graphLineLimit
        if (limit <= 0 || edges.length <= limit)
            return null
        var order = []
        for (var i = 0; i < edges.length; i++) {
            var a = info[edges[i].a], b = info[edges[i].b]
            order.push([(a ? a.usedBy : 0) + (b ? b.usedBy : 0) + (edges[i].kind !== "normal" ? 1000 : 0), i])
        }
        order.sort(function (x, y) { return y[0] - x[0] })
        var keep = {}
        for (var k = 0; k < limit; k++)
            keep[order[k][1]] = true
        return keep
    }
    function edgeColor(kind) {
        return kind === "cycle" ? Constants.linkCycle : kind === "risk" ? Constants.linkRisk : Constants.linkNormal
    }

    // ---- 選取、搜尋、篩選 ----
    property int picked: -1
    property int hoveredIndex: -1
    property string filterText: ""
    property string filterKind: ""               // "" / issues / critical / high / medium / low / core
    property vector3d focusPoint: Qt.vector3d(0, 0, 0)
    readonly property bool filtering: filterText !== "" || filterKind !== ""

    readonly property var neighbours: {
        var map = {}
        for (var i = 0; i < edges.length; i++) {
            var e = edges[i]
            if (!map[e.a]) map[e.a] = {}
            if (!map[e.b]) map[e.b] = {}
            map[e.a][e.b] = 1
            map[e.b][e.a] = 1
        }
        return map
    }
    function passes(n) {
        if (filterKind === "issues" && n.issues === 0) return false
        if (filterKind === "core" && !n.core) return false
        if (["critical", "high", "medium", "low"].indexOf(filterKind) >= 0 && n.severity !== filterKind) return false
        return filterText === "" || n.path.toLowerCase().indexOf(filterText.toLowerCase()) >= 0
    }
    readonly property var pass: info.map(function (n) { return graph.passes(n) })
    readonly property var matches: {
        var out = []
        if (!filtering)
            return out
        for (var i = 0; i < info.length && out.length < 80; i++)
            if (pass[i])
                out.push(i)
        // 核心檔案依被匯入的次數排;其餘先看問題多的
        out.sort(function (a, b) {
            return filterKind === "core" ? info[b].usedBy - info[a].usedBy
                                         : info[b].issues - info[a].issues || info[b].usedBy - info[a].usedBy
        })
        return out
    }
    // 沒畫出來的檔案也要找(R5-1):大型專案只畫行數最多的 320 個,原本搜尋與篩選只看畫出來的,
    // 「嚴重」加上「asset」會說沒有符合的檔案,其實是有、只是沒畫。沒畫出來的符合檔案列在清單後面,可以要求畫出來
    readonly property var hiddenHits: filtering && !follow && Backend.neuroHidden > 0
                                      ? Backend.neuroFindHidden(filterText, filterKind) : ({ "total": 0, "rows": [] })
    readonly property int matchTotal: matches.length + hiddenHits.total
    readonly property var matchRows: {
        var out = []
        for (var i = 0; i < matches.length; i++)
            out.push({ "i": matches[i], "f": null })
        var rows = hiddenHits.rows || []
        for (var k = 0; k < rows.length; k++)
            out.push({ "i": -1, "f": rows[k] })
        return out
    }
    // 把沒畫出來的檔案畫出來(它們先佔圖上的位置),畫好之後選到 pickPath
    property string pendingPick: ""
    function showHidden(paths, pickPath) {
        if (paths.length === 0)
            return
        pendingPick = pickPath || ""
        Backend.neuroInclude(paths)
    }
    function pickPending() {
        if (pendingPick === "")
            return
        for (var i = 0; i < info.length; i++)
            if (info[i].path === pendingPick) {
                pendingPick = ""
                pick(i)
                return
            }
    }
    function related(i) {
        return centre < 0 || i === centre || (neighbours[centre] !== undefined && neighbours[centre][i] === 1)
    }
    function dimmed(i) {
        if (pickedCell >= 0)
            return false                                   // 選了函式:留下來的檔案都是有關的,不用再變暗
        return (!follow && filtering && !pass[i]) || !related(i)
    }
    // 「正在處理」視角:正在檢查的節點到它最遠的相關節點有多遠,鏡頭距離跟著它
    readonly property real followReach: {
        if (!follow || focusIndex < 0)
            return reach * 0.5
        var origin = pointAt(focusIndex), far = reach * 0.22, near = neighbours[focusIndex]
        for (var key in near)
            far = Math.max(far, pointAt(parseInt(key)).minus(origin).length())
        return far
    }
    function pick(i) {
        pickedCell = -1
        picked = i
        pan = Qt.vector3d(0, 0, 0)
        focusPoint = i >= 0 ? pointAt(i) : Qt.vector3d(0, 0, 0)
    }
    onInfoChanged: { if (picked >= info.length) pick(-1); pickPending() }

    // ---- 脈動:一個共用的節拍 ----
    property real beat: 0
    SequentialAnimation {
        running: graph.alive
        loops: Animation.Infinite
        NumberAnimation { target: graph; property: "beat"; from: 0; to: 1; duration: 1300; easing.type: Easing.InOutSine }
        NumberAnimation { target: graph; property: "beat"; from: 1; to: 0; duration: 1300; easing.type: Easing.InOutSine }
    }
    // 正在檢查的節點向外擴散的光圈
    property real ripple: 0
    NumberAnimation {
        running: graph.alive && graph.scanning
        loops: Animation.Infinite
        target: graph; property: "ripple"; from: 0; to: 1; duration: 1400
    }
    // 整顆球慢慢轉,看得到立體感。滑鼠移到圖上、選了節點或在篩選時停下來,方便找東西
    property real spinAngle: 0
    readonly property bool turning: alive && layoutMode === "structure" && !follow
                                    && (scanning || (!pointer.hovered && picked < 0 && !filtering))
    FrameAnimation {
        running: graph.turning
        onTriggered: graph.spinAngle = (graph.spinAngle + frameTime * 9) % 360
    }

    // ---- 連線:依種類合成幾個幾何體。只在節點移動或連線長出來的時候重算 ----
    property real shownAnim: Backend.neuroEdgesShown
    Behavior on shownAnim {
        NumberAnimation { duration: Backend.reduceMotion ? 0 : 420 }
    }
    // 哪兩個檔案之間有資料流動(一個寫進資料表、另一個讀出來;或處理資料的函式互相呼叫)
    readonly property var dataPairs: {
        var map = {}
        var pairs = dataPairList
        for (var i = 0; i < pairs.length; i++)
            map[pairs[i][0] * 100000 + pairs[i][1]] = true
        return map
    }
    readonly property var lines: {
        var normal = [], cycle = [], risk = [], lit = [], data = [], both = []
        if (!built)
            return { "normal": normal, "cycle": cycle, "risk": risk, "lit": lit, "data": data, "both": both }
        var seen = {}
        var count = pickedCell >= 0 ? 0 : Math.min(edges.length, Math.ceil(shownAnim)), c = centre
        var keep = keptEdges
        for (var i = 0; i < count; i++) {
            if (keep && !keep[i] && !(c >= 0 && (edges[i].a === c || edges[i].b === c)))
                continue                                      // 只畫重要的線時,選到的檔案的線照樣畫
            var e = edges[i], a = pointAt(e.a), b = pointAt(e.b)
            var grow = shownAnim - i                          // 最後幾條還在長:從來源長到目標
            if (grow < 1)
                b = a.plus(b.minus(a).times(Math.max(0, grow)))
            var flows = dataPairs[e.a * 100000 + e.b] || dataPairs[e.b * 100000 + e.a]
            seen[e.a * 100000 + e.b] = true
            seen[e.b * 100000 + e.a] = true
            if (c >= 0 && (e.a === c || e.b === c)) {
                lit.push(a); lit.push(b)
            } else if (flows && e.kind !== "cycle") {
                both.push(a); both.push(b)                    // 功能上有關,資料也在這兩個檔案之間流動
            } else if (e.kind === "cycle") {
                cycle.push(a); cycle.push(b)
            } else if (e.kind === "risk") {
                risk.push(a); risk.push(b)
            } else if (!(cellsOn && finePairs[e.a * 100000 + e.b])) {
                normal.push(a); normal.push(b)
            }
        }
        // 只有資料流、沒有匯入關係的(例如透過同一張資料表)
        var pairs = pickedCell >= 0 || scanning ? [] : dataPairList
        for (var p = 0; p < pairs.length; p++) {
            var x = pairs[p][0], y = pairs[p][1]
            if (seen[x * 100000 + y] || !info[x] || !info[y])
                continue
            seen[x * 100000 + y] = true
            seen[y * 100000 + x] = true
            if (c >= 0 && (x === c || y === c)) {
                lit.push(pointAt(x)); lit.push(pointAt(y))
            } else {
                data.push(pointAt(x)); data.push(pointAt(y))
            }
        }
        return { "normal": normal, "cycle": cycle, "risk": risk, "lit": lit, "data": data, "both": both }
    }
    // ---- 函式與類別的小節點 ----
    // 每個檔案節點周圍均勻撒一圈小的八面體,數量就是這個檔案有幾個函式、類別與方法。
    // 所有小節點合成兩個幾何體(一般的、有問題的),不是一個節點一個物件;節點移動的途中不畫,停下來才算一次。
    property bool showCells: Constants.graphCells
    onShowCellsChanged: if (Constants.graphCells !== showCells) Constants.graphCells = showCells
    property int linksPerPair: Constants.graphLinksPerPair
    onLinksPerPairChanged: if (Constants.graphLinksPerPair !== linksPerPair) Constants.graphLinksPerPair = linksPerPair
    property bool showNames: Constants.graphNames
    onShowNamesChanged: if (Constants.graphNames !== showNames) Constants.graphNames = showNames
    property var pickedNames: []
    onPickedChanged: { wake.poke(); pickedNames = picked >= 0 && info[picked] ? Backend.fileSymbols(info[picked].path) : [] }
    // 選到的函式(在選取的檔案裡是第幾個;-1 表示沒有選)。選了之後,圖上只留它、和它有呼叫關係的函式、以及它們之間的線
    property var symbolHits: []                  // 名稱符合搜尋字的函式:[{node, k, name, path, issues}]
    property int pickedCell: -1
    function pickCell(i, k) {
        if (i !== picked)
            pick(i)
        pickedCell = k
    }
    readonly property var cellFocus: {
        var files = {}, cells = {}, list = []
        if (pickedCell < 0 || picked < 0)
            return { "files": files, "cells": cells, "list": list, "out": 0, "into": 0 }
        var calls = callRows, out = 0, into = 0
        files[picked] = true
        cells[picked + ":" + pickedCell] = true
        list.push({ "i": picked, "k": pickedCell, "chosen": true })
        for (var c = 0; c < calls.length; c++) {
            var call = calls[c], other = null
            if (call[0] === picked && call[1] === pickedCell) { other = [call[2], call[3]]; out++ }
            else if (call[2] === picked && call[3] === pickedCell) { other = [call[0], call[1]]; into++ }
            if (other && !cells[other[0] + ":" + other[1]]) {
                files[other[0]] = true
                cells[other[0] + ":" + other[1]] = true
                list.push({ "i": other[0], "k": other[1], "chosen": false })
            }
        }
        return { "files": files, "cells": cells, "list": list, "out": out, "into": into }
    }
    property var nameCache: ({})
    function cellName(i, k) {
        var node = info[i]
        if (!node)
            return ""
        if (nameCache[node.path] === undefined)
            nameCache[node.path] = Backend.fileSymbols(node.path)
        var item = nameCache[node.path][k]
        return item ? item.name : ""
    }
    Connections {
        target: Backend
        function onNeuroChanged() { graph.nameCache = ({}); graph.pickedCell = -1 }
    }
    property bool fileTint: Constants.graphTint
    onFileTintChanged: if (Constants.graphTint !== fileTint) Constants.graphTint = fileTint
    readonly property bool cellsOn: showCells && !follow && !scanning && symbolRows.length > 0
    // 每個檔案節點裡面有幾個函式(沒有的就是 undefined)
    readonly property var cellCounts: {
        var map = {}
        var rows = symbolRows
        for (var r = 0; r < rows.length; r++)
            map[rows[r].i] = rows[r].n
        return map
    }
    // 哪兩個檔案之間已經有函式層級的連線(這種就不再畫檔案對檔案的線)
    readonly property var finePairs: {
        var map = {}
        var calls = callRows
        for (var c = 0; c < calls.length; c++) {
            map[calls[c][0] * 100000 + calls[c][2]] = true
            map[calls[c][2] * 100000 + calls[c][0]] = true
        }
        return map
    }
    function shellRadius(i) {
        var node = info[i]
        return node ? shellBase(i) * Math.min(2.6, 1 + 0.07 * (spreadNow - 1)) * (fileSpread[i] || 1) : 0
    }
    // 殼原本的半徑(不含散開):函式節點的大小照這個算,殼變大時函式節點不會跟著變大
    function shellBase(i) {
        var node = info[i]
        return node ? node.size * 0.62 * Math.max(1, Math.min(2.2, reach / 420)) * 50 * 1.9 * nodeScale : 0
    }
    // 第 k 個函式在檔案節點裡的位置:均勻分布在殼的內側(只有一個時放正中間)
    function cellAt(i, k, n) {
        var centre = pointAt(i)
        if (n <= 1)
            return centre
        var y = 1 - 2 * (k + 0.5) / n, ring = Math.sqrt(1 - y * y), a = k * 2.399963
        var far = shellRadius(i) * (n <= 4 ? 0.42 : 0.66) * (k % 2 === 0 || n < 12 ? 1 : 0.62)
        return Qt.vector3d(centre.x + ring * Math.cos(a) * far, centre.y + y * far, centre.z + ring * Math.sin(a) * far)
    }
    readonly property var cells: {
        var links = [], plain = [], hot = []
        var rows = symbolRows
        var lit = []
        if (!cellsOn || !settled || !built)
            return { "links": links, "lit": lit, "plain": plain, "hot": hot, "chosen": [] }
        var drawn = 0, only = pickedCell >= 0 ? cellFocus.cells : null, chosen = []
        for (var r = 0; r < rows.length && drawn < 4200; r++) {
            var row = rows[r]
            if (!info[row.i] || (only && !cellFocus.files[row.i]))
                continue
            var s = shellBase(row.i) * Math.max(0.07, Math.min(0.2, 0.5 / Math.sqrt(row.n)))
            var flagged = {}
            for (var h = 0; h < row.hot.length; h++)
                flagged[row.hot[h]] = true
            for (var k = 0; k < row.n; k++, drawn++) {
                if (only && !only[row.i + ":" + k])
                    continue
                var p = cellAt(row.i, k, row.n)
                var mineCell = only && row.i === picked && k === pickedCell
                var out = mineCell ? chosen : flagged[k] ? hot : plain, e = mineCell ? s * 1.7 : flagged[k] ? s * 1.25 : s
                // 每個函式節點只給中心與半徑四個數字,八面體的頂點由 CellMesh 組(R5-1:原本每個產生 24 個向量物件,
                // 大型專案一次十萬個,切到 3D、換排法停下來時畫面停住)
                out.push(p.x, p.y, p.z, e)
            }
        }
        // 函式呼叫函式:線從一個函式節點拉到另一個函式節點
        var shown = {}
        var calls = callRows
        for (var c = 0; c < calls.length; c++) {
            var call = calls[c], na = cellCounts[call[0]], nb = cellCounts[call[2]]
            if (na === undefined || nb === undefined || call[1] >= na || call[3] >= nb)
                continue
            if (only && !((call[0] === picked && call[1] === pickedCell) || (call[2] === picked && call[3] === pickedCell)))
                continue
            var mine = picked >= 0 && (call[0] === picked || call[2] === picked)
            if (!mine) {
                // 兩個檔案之間常常有幾十個呼叫,全部畫出來會變成一整片。平常每一對檔案只畫幾條代表
                var pair = Math.min(call[0], call[2]) * 100000 + Math.max(call[0], call[2])
                shown[pair] = (shown[pair] || 0) + 1
                if (call[0] !== call[2] && shown[pair] > linksPerPair)
                    continue
            }
            var out2 = mine ? lit : links
            out2.push(cellAt(call[0], call[1], na)); out2.push(cellAt(call[2], call[3], nb))
        }
        return { "links": links, "lit": lit, "plain": plain, "hot": hot, "chosen": chosen }
    }

    function frame(rows) {
        var out = []
        for (var i = 0; i < rows.length; i++) {
            var r = rows[i]
            out.push(warp(r[0] * unit, r[1] * unit, r[2] * unit))
            out.push(warp(r[3] * unit, r[4] * unit, r[5] * unit))
        }
        return out
    }
    readonly property bool quiet: centre >= 0 || (filtering && !follow)      // 有強調的對象時,其餘的線退到背景
    property real frameOpacity: layoutMode === "structure" && pickedCell < 0 ? 1 : 0           // 球面網格只在球狀排法顯示
    Behavior on frameOpacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : 500 } }

    // ---- 第一次建立分段(R10-1)----
    // 一次全部建好的話,第一格要畫的東西太多(發光效果的畫布、幾百個球、幾千條線與函式節點),
    // 繪圖執行緒那一格要半秒,畫面停住。分成三格:先只有背景、星塵與發光效果,下一格加上節點,
    // 再下一格才加上連線、外框、函式節點與光暈。每一格畫完(frameSwapped)才進下一段;看不到這張圖時不往下建
    property int stage: 0
    readonly property bool built: stage >= 2
    Connections {
        target: graph.Window.window
        enabled: graph.stage < 2
        function onFrameSwapped() { if (graph.visible) graph.stage++ }
    }

    // ---- 2D 標籤對位 ----
    property bool ready: false
    property int rev: 0
    property int settling: 3
    Timer { interval: 80; running: true; onTriggered: { graph.ready = true; graph.rev++ } }
    onWidthChanged: settling = 3
    onHeightChanged: settling = 3
    onTChanged: rev++
    onSpinAngleChanged: rev++
    Connections {
        target: graph.Window.window
        function onFrameSwapped() {
            if (graph.settling > 0 && graph.visible) {
                graph.settling--
                graph.rev++
            }
        }
    }
    function project(v) {
        var bump = graph.rev + view.width + view.height
        if (!graph.ready)
            return Qt.vector3d(-999, -999, 0)
        return view.mapFrom3DScene(spin.mapPositionToScene(v))
    }

    // ---- 鏡頭:旋轉、平移、縮放 ----
    property vector3d pan: Qt.vector3d(0, 0, 0)
    property real zoom: 1
    readonly property vector3d target: follow && focusIndex >= 0
                                       ? spin.mapPositionToScene(pointAt(focusIndex)).plus(pan) : focusPoint.plus(pan)

    Rectangle {
        id: backdrop
        anchors.fill: parent
        radius: Constants.cardRadius
        color: Constants.space
        clip: true

        // 很淡的光:中間一團深藍、角落一點紫,幾乎看不出邊界
        Repeater {
            model: [
                { "x": 0.50, "y": 0.50, "r": 0.50, "c": Constants.nebulaBlue, "a": 0.20 },
                { "x": 0.16, "y": 0.14, "r": 0.34, "c": Constants.nebulaViolet, "a": 0.09 }
            ]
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
        // 四周壓暗:視線留在中間的圖上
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

    View3D {
        id: view
        anchors.fill: parent
        camera: camera
        renderMode: graph.inline ? View3D.Inline : View3D.Offscreen

        environment: ExtendedSceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            // 反鋸齒 2 倍(R10-1;原本 4 倍):線與球的邊看不出差別,這一張圖少佔約 30 MB(先畫到另一張圖再貼上的那一張)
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
            position: graph.target
            eulerRotation: Qt.vector3d(-14, 0, 0)
            Behavior on position {
                enabled: !panDrag.active
                Vector3dAnimation {
                    duration: Backend.reduceMotion ? 0 : Constants.travel + 200
                    easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
                }
            }
            PerspectiveCamera {
                id: camera
                // 視角收窄(26 度)、鏡頭退遠:廣角會把畫面邊緣的球拉成橢圓。1.58 = tan(20°) / tan(13°),框到的範圍和原本一樣
                z: (graph.follow ? Math.max(graph.followReach * 3.0, graph.reach * 0.6) : graph.reach * 4.0 * graph.eye) * graph.zoom * 1.58
                clipNear: 10
                clipFar: graph.reach * 90
                fieldOfView: 26
                onSceneTransformChanged: { graph.rev++; graph.settling = 3 }
                Behavior on z {
                    enabled: !Backend.reduceMotion
                    NumberAnimation { duration: 160; easing.type: Easing.OutCubic }
                }
            }
        }

        // 主光從右上前方、補光從左後方:球有明暗面,才不會平
        DirectionalLight { eulerRotation: Qt.vector3d(-38, 46, 0); brightness: 2.3; ambientColor: Constants.ambient3d }
        DirectionalLight { eulerRotation: Qt.vector3d(24, -140, 0); brightness: 0.55; color: Constants.fillLight }

        // ---- 立體的背景:不跟著球轉,所以球轉動、拖曳時看得出前後。刻意做得很暗,不搶圖的戲 ----
        Node {
            id: scenery
            readonly property real k: graph.reach / 400 * graph.eye
            scale: Qt.vector3d(k, k, k)

            // 遠的星塵:多、小、暗
            RandomInstancing {
                id: farDust
                instanceCount: 560
                randomSeed: 11
                position: InstanceRange { from: Qt.vector3d(-3000, -1900, -3000); to: Qt.vector3d(3000, 1900, 3000) }
                scale: InstanceRange { from: Qt.vector3d(0.010, 0.010, 0.010); to: Qt.vector3d(0.030, 0.030, 0.030); proportional: true }
                color: InstanceRange { from: Constants.starFrom; to: Constants.starTo }
            }
            Model {
                source: "#Sphere"
                instancing: farDust
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: "white"
                    alphaMode: PrincipledMaterial.Blend
                    opacity: 0.42
                }
            }
            // 近的星塵:少、稍大,在圖的前後,轉動時移動得比較快
            RandomInstancing {
                id: nearDust
                instanceCount: 70
                randomSeed: 29
                position: InstanceRange { from: Qt.vector3d(-1500, -950, -1500); to: Qt.vector3d(1500, 950, 1500) }
                scale: InstanceRange { from: Qt.vector3d(0.022, 0.022, 0.022); to: Qt.vector3d(0.048, 0.048, 0.048); proportional: true }
                color: InstanceRange { from: Constants.dustFrom; to: Constants.skyPale }
            }
            Model {
                source: "#Sphere"
                instancing: nearDust
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: "white"
                    alphaMode: PrincipledMaterial.Blend
                    opacity: 0.5
                }
            }
        }

        Node {
            id: spin
            eulerRotation.y: graph.spinAngle

            // ---- 球心的光:最多檔案依賴的核心區 ----
            Model {
                source: "#Sphere"
                visible: Backend.neuroCore > 0 && graph.frameOpacity > 0 && !graph.follow
                readonly property real wide: Backend.neuroCore * graph.unit * 3.2 / 100
                scale: Qt.vector3d(wide, wide, wide)
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.coreGlow
                    alphaMode: PrincipledMaterial.Blend
                    opacity: graph.frameOpacity * (0.012 + 0.014 * graph.beat)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }

            // ---- 同一層相鄰節點之間的細線:外層是青色,裡面那層是紫色 ----
            Model {
                visible: graph.frameOpacity > 0 && outerFrame.positions.length > 0 && !graph.follow && graph.lineOn("frame") && !graph.hideRest
                geometry: ProceduralMesh {
                    id: outerFrame
                    primitiveMode: ProceduralMesh.Lines
                    positions: graph.built ? graph.frame(graph.meshRows.outer || []) : []
                }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: graph.lineColor("frame", Constants.linkMesh)
                    alphaMode: PrincipledMaterial.Blend
                    opacity: graph.frameOpacity * (graph.quiet ? 0.06 : 0.20)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            Model {
                visible: graph.frameOpacity > 0 && innerFrame.positions.length > 0 && !graph.follow && graph.lineOn("frame") && !graph.hideRest
                geometry: ProceduralMesh {
                    id: innerFrame
                    primitiveMode: ProceduralMesh.Lines
                    positions: graph.built ? graph.frame(graph.meshRows.inner || []) : []
                }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.innerFrame
                    alphaMode: PrincipledMaterial.Blend
                    opacity: graph.frameOpacity * (graph.quiet ? 0.05 : 0.18)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }

            // ---- 匯入關係 ----
            Model {
                visible: normalLines.positions.length > 0 && !graph.follow && graph.lineOn("import") && !graph.hideRest
                geometry: ProceduralMesh { id: normalLines; primitiveMode: ProceduralMesh.Lines; positions: graph.lines.normal }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: graph.lineColor("import", Constants.linkNormal)
                    alphaMode: PrincipledMaterial.Blend
                    opacity: Math.min(1, (graph.quiet ? 0.07 : 0.55) * graph.lineBoost)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            Model {
                visible: cycleLines.positions.length > 0 && !graph.follow && graph.lineOn("cycle") && !graph.hideRest
                geometry: ProceduralMesh { id: cycleLines; primitiveMode: ProceduralMesh.Lines; positions: graph.lines.cycle }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: graph.lineColor("cycle", Constants.linkCycle)
                    alphaMode: PrincipledMaterial.Blend
                    opacity: Math.min(1, (graph.quiet ? 0.12 : 0.95) * graph.lineBoost)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            Model {
                visible: riskLines.positions.length > 0 && !graph.follow && graph.lineOn("risk") && !graph.hideRest
                geometry: ProceduralMesh { id: riskLines; primitiveMode: ProceduralMesh.Lines; positions: graph.lines.risk }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: graph.lineColor("risk", Constants.linkRisk)
                    alphaMode: PrincipledMaterial.Blend
                    opacity: Math.min(1, (graph.quiet ? 0.10 : 0.85) * graph.lineBoost)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            // 資料流關聯(綠)、功能與資料流都有(紫)
            Model {
                visible: dataLines.positions.length > 0 && !graph.follow && graph.lineOn("data") && !graph.hideRest
                geometry: ProceduralMesh { id: dataLines; primitiveMode: ProceduralMesh.Lines; positions: graph.lines.data }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: graph.lineColor("data", graph.linkData)
                    alphaMode: PrincipledMaterial.Blend
                    opacity: Math.min(1, (graph.quiet ? 0.08 : 0.8) * graph.lineBoost)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            Model {
                visible: bothLines.positions.length > 0 && !graph.follow && graph.lineOn("both") && !graph.hideRest
                geometry: ProceduralMesh { id: bothLines; primitiveMode: ProceduralMesh.Lines; positions: graph.lines.both }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: graph.lineColor("both", graph.linkBoth)
                    alphaMode: PrincipledMaterial.Blend
                    opacity: Math.min(1, (graph.quiet ? 0.10 : 0.95) * graph.lineBoost)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            // 被強調的節點的連線:最亮
            Model {
                visible: litLines.positions.length > 0
                geometry: ProceduralMesh { id: litLines; primitiveMode: ProceduralMesh.Lines; positions: graph.lines.lit }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: graph.follow ? Constants.followGlow : Constants.glow
                    depthDrawMode: Material.NeverDepthDraw
                }
            }

            // 一個單位圓(半徑 1,在 XY 平面上)。外環用它,而且永遠轉成正對鏡頭,所以從任何角度看都是正圓
            ProceduralMesh {
                id: circleGeometry
                primitiveMode: ProceduralMesh.Lines
                positions: {
                    var out = [], n = 72
                    for (var i = 0; i < n; i++) {
                        var a = i * 2 * Math.PI / n, b = (i + 1) * 2 * Math.PI / n
                        out.push(Qt.vector3d(Math.cos(a), Math.sin(a), 0))
                        out.push(Qt.vector3d(Math.cos(b), Math.sin(b), 0))
                    }
                    return out
                }
            }
            // 三個互相垂直的單位圓(半徑 1),每個有問題的節點共用這一份
            ProceduralMesh {
                id: ringGeometry
                primitiveMode: ProceduralMesh.Lines
                positions: {
                    var out = [], n = 40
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

            // ---- 函式與類別:檔案節點裡面的小節點;函式呼叫函式的地方有線相連。有問題的是橘色 ----
            Model {
                visible: graph.cells.links.length > 0 && graph.lineOn("calls") && !graph.hideRest
                geometry: ProceduralMesh { primitiveMode: ProceduralMesh.Lines; positions: graph.cells.links }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: graph.lineColor("calls", Constants.linkCalls)
                    alphaMode: PrincipledMaterial.Blend
                    opacity: graph.quiet ? 0.07 : 0.42
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            // 選到的那一個函式:白色、大一點
            Model {
                visible: graph.cells.chosen.length > 0
                geometry: CellMesh { cells: graph.cells.chosen }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.white
                    cullMode: Material.NoCulling
                }
            }
            // 選取的檔案:它的函式連線全部畫出來,最亮
            Model {
                visible: graph.cells.lit.length > 0
                geometry: ProceduralMesh { primitiveMode: ProceduralMesh.Lines; positions: graph.cells.lit }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.glow
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            Model {
                visible: graph.cells.plain.length > 0
                geometry: CellMesh { cells: graph.cells.plain }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.cyanSoft
                    cullMode: Material.NoCulling
                    alphaMode: PrincipledMaterial.Blend
                    opacity: graph.quiet ? 0.18 : 0.85
                }
            }
            Model {
                visible: graph.cells.hot.length > 0
                geometry: CellMesh { cells: graph.cells.hot }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.high
                    cullMode: Material.NoCulling
                    alphaMode: PrincipledMaterial.Blend
                    opacity: graph.quiet ? 0.3 : 0.75 + 0.25 * graph.beat
                }
            }

            // ---- 節點 ----
            // 每個節點只有一個 Model(R10-1:原本外面再包一個 Node、各自一組登場動畫、有問題的再加光暈的 Loader 與圈)
            Repeater3D {
                model: graph.stage >= 1 ? Backend.neuro : null
                delegate: Model {
                    id: cell

                    required property int index
                    required property real size
                    required property int issues
                    required property string severity
                    required property int usedBy
                    required property int level
                    required property bool hot
                    required property bool focus

                    readonly property int cellIndex: index
                    readonly property bool dim: graph.dimmed(index)
                    readonly property bool chosen: graph.picked === index && !graph.follow
                    readonly property bool current: graph.focusIndex === index      // 正在檢查(已經穩住的那一個)
                    readonly property bool flagged: graph.scanning ? hot : issues > 0
                    onFlaggedChanged: graph.setFlag(index, flagged)
                    Component.onCompleted: graph.setFlag(index, flagged)
                    readonly property color hue: graph.depColor(usedBy)
                    readonly property real rank: graph.depRank(usedBy)
                    visible: graph.nodeShown(index)
                    // 檢測中:還沒檢查的暗,每檢查完一階亮一階
                    readonly property real lit: graph.scanning ? [0.22, 0.5, 0.78, 1][Math.max(0, Math.min(3, level))] : 1
                    // 裡面有函式節點的檔案:變成一個透明的殼,比原本大,函式節點才放得進去
                    readonly property bool shell: graph.isShell(index)
                    readonly property real across: graph.acrossOf(index) * graph.grownOf(index)

                    position: graph.pointAt(index)

                    // 節點本身:半透明、有高光的玻璃球
                    source: "#Sphere"
                    pickable: true
                    scale: Qt.vector3d(across, across, across)
                    materials: PrincipledMaterial {
                        baseColor: cell.dim ? Constants.cellDim : cell.shell && !graph.fileTint ? Constants.shellPale : cell.hue
                        roughness: 0.22
                        specularAmount: 1
                        clearcoatAmount: 0.6
                        clearcoatRoughnessAmount: 0.15
                        alphaMode: PrincipledMaterial.Blend
                        // 殼:很透明,而且不寫入深度,所以裡面的函式節點與連線一定看得到,轉到哪個角度都不會被殼切掉
                        opacity: cell.dim ? (cell.shell ? 0.05 : 0.30)
                               : !cell.shell ? 1 : !graph.fileTint ? 0.035 : cell.current || cell.chosen ? 0.24 : 0.10
                        depthDrawMode: cell.shell ? Material.NeverDepthDraw : Material.OpaqueOnlyDepthDraw
                        cullMode: Material.BackFaceCulling
                        emissiveFactor: {
                            if (cell.shell) {
                                var glow = cell.dim || !graph.fileTint ? 0.02 : 0.05 + 0.12 * cell.rank
                                return Qt.vector3d(cell.hue.r * glow, cell.hue.g * glow, cell.hue.b * glow)
                            }
                            // 自發光只留一點(暗面不會全黑);立體感來自燈光打出來的亮面與暗面。
                            // 被依賴越多的自發光越強,核心看起來在發光
                            var gain = cell.dim ? 0.02 : cell.current || cell.chosen ? 1.1
                                     : (0.10 + 0.42 * cell.rank * cell.rank) * cell.lit
                            gain *= graph.inline && !cell.dim ? 1.8 : 1      // 直接畫進畫面時沒有發光效果:節點自己亮一點
                            return Qt.vector3d(cell.hue.r * gain, cell.hue.g * gain, cell.hue.b * gain)
                        }
                        Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : 260 } }
                    }
                }
            }

            // ---- 光暈:這個檔案有問題。顏色是那一級的問題,會緩慢明暗。沒有問題的節點沒有光暈 ----
            // 一個等級一圈,同心:低在最裡面,嚴重在最外面。檔案有幾種等級的問題就有幾圈。
            // 全部的圈是同一個 Model(R10-1 instancing:原本一個圈一個 Model,220 個有問題的檔案就是好幾百個物件)。
            // 圈永遠正對鏡頭(把整張圖的旋轉抵銷掉,再轉成鏡頭的方向:facing),所以不管怎麼轉都是正圓
            Model {
                objectName: "neuroHalos"
                visible: halos.count > 0
                geometry: circleGeometry
                instancing: RowInstances {
                    id: halos
                    rows: graph.haloRows
                    facing: spin.sceneRotation.conjugated().times(camera.sceneRotation)
                }
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.white
                    alphaMode: PrincipledMaterial.Blend
                    opacity: 0.75 + 0.25 * graph.beat
                    depthDrawMode: Material.NeverDepthDraw
                }
            }

            // ---- 選取的節點:白色的外圈(整張圖共用一個)----
            Model {
                readonly property var node: graph.picked >= 0 && !graph.follow ? graph.info[graph.picked] : undefined
                readonly property real wide: (node ? node.size : 0.2) * 0.62 * Math.max(1, Math.min(2.2, graph.reach / 420)) * 3 * graph.nodeScale
                source: "#Sphere"
                visible: node !== undefined
                position: graph.pointAt(Math.max(0, graph.picked))
                scale: Qt.vector3d(wide, wide, wide)
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.ink
                    alphaMode: PrincipledMaterial.Blend
                    opacity: 0.16
                    depthDrawMode: Material.NeverDepthDraw
                }
            }
            // ---- 正在檢查的節點:向外擴散的光圈(整張圖共用一個,跟著檢查的檔案移動)----
            Model {
                readonly property var node: graph.focusIndex >= 0 ? graph.info[graph.focusIndex] : undefined
                readonly property real wide: (node ? node.size : 0.2) * 0.62 * Math.max(1, Math.min(2.2, graph.reach / 420)) * graph.nodeScale
                                             * (1.4 + 3.2 * (Backend.reduceMotion ? 0.4 : graph.ripple))
                source: "#Sphere"
                visible: node !== undefined
                position: graph.pointAt(Math.max(0, graph.focusIndex))
                scale: Qt.vector3d(wide, wide, wide)
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    baseColor: Constants.glow
                    alphaMode: PrincipledMaterial.Blend
                    opacity: Backend.reduceMotion ? 0.25 : 0.55 * (1 - graph.ripple)
                    depthDrawMode: Material.NeverDepthDraw
                }
            }

            // ---- 沿著連線流動的訊號 ----
            Repeater3D {
                model: graph.follow ? 8 : 20
                delegate: Model {
                    id: spark

                    required property int index
                    property int edge: -1
                    property real u: 0
                    property bool reverse: false
                    readonly property var link: edge >= 0 && edge < graph.edges.length ? graph.edges[edge] : null

                    function hop() {
                        var count = Math.min(Math.floor(graph.shownAnim), graph.edges.length)
                        if (count <= 0) {
                            edge = -1
                            return
                        }
                        var chosen = Math.floor(Math.random() * count)
                        // 有強調的節點(正在檢查的、或選取的)時,訊號優先走它的連線
                        var centre = graph.scanning ? graph.focusIndex : graph.picked
                        if (centre >= 0 && (graph.follow || index % 3 !== 0)) {
                            for (var tries = 0; tries < 24; tries++) {
                                var probe = Math.floor(Math.random() * count)
                                if (graph.edges[probe].a === centre || graph.edges[probe].b === centre) {
                                    chosen = probe
                                    break
                                }
                            }
                        }
                        reverse = Math.random() < 0.5
                        edge = chosen
                    }

                    source: "#Sphere"
                    visible: link !== null && graph.alive && edge < graph.shownAnim
                             && (!graph.quiet || link.a === graph.centre || link.b === graph.centre)
                    position: {
                        if (link === null)
                            return Qt.vector3d(0, 0, 0)
                        var a = graph.pointAt(link.a), b = graph.pointAt(link.b)
                        var k = reverse ? 1 - u : u
                        return a.plus(b.minus(a).times(k))
                    }
                    scale: Qt.vector3d(graph.reach * 0.00011 * graph.nodeScale, graph.reach * 0.00011 * graph.nodeScale,
                                       graph.reach * 0.00011 * graph.nodeScale)
                    materials: PrincipledMaterial {
                        lighting: PrincipledMaterial.NoLighting
                        baseColor: spark.link !== null && spark.link.kind !== "normal"
                                   ? graph.edgeColor(spark.link.kind) : Constants.glow
                    }

                    SequentialAnimation {
                        running: graph.alive
                        loops: Animation.Infinite
                        PauseAnimation { duration: 120 + (spark.index * 173) % 1100 }
                        ScriptAction { script: spark.hop() }
                        NumberAnimation { target: spark; property: "u"; from: 0; to: 1; duration: 760 + (spark.index * 97) % 520 }
                    }
                }
            }
        }
    }

    // ---- 操作:左鍵旋轉、中鍵平移、滾輪縮放 ----
    DragHandler {
        id: turnDrag
        target: null
        acceptedButtons: Qt.LeftButton
        property vector3d from
        onActiveChanged: if (active) { tilt.stop(); from = pivot.eulerRotation; wake.poke() }
        onTranslationChanged: {
            wake.poke()
            pivot.eulerRotation = Qt.vector3d(
                Math.max(-89, Math.min(89, from.x - translation.y * 0.3)), from.y - translation.x * 0.3, 0)
        }
    }
    DragHandler {
        id: panDrag
        target: null
        acceptedButtons: Qt.MiddleButton | Qt.RightButton
        property vector3d from
        onActiveChanged: if (active) from = graph.pan
        onTranslationChanged: {
            // 畫面上的一個像素,在鏡頭對準的那個深度是多少距離
            var perPixel = camera.z * 2 * Math.tan(camera.fieldOfView * Math.PI / 360) / Math.max(1, view.height)
            graph.pan = from.minus(camera.right.times(translation.x * perPixel))
                            .plus(camera.up.times(translation.y * perPixel))
        }
    }
    WheelHandler {
        onWheel: function (event) {
            graph.zoom = Math.max(0.2, Math.min(4, graph.zoom * (event.angleDelta.y > 0 ? 1 / 1.15 : 1.15)))
        }
    }
    HoverHandler {
        id: pointer
        enabled: !graph.follow
        onPointChanged: {
            wake.pokeAt(point.position)
            if (turnDrag.active || panDrag.active)
                return
            var hit = view.pick(point.position.x, point.position.y)
            graph.hoveredIndex = hit.objectHit && hit.objectHit.cellIndex !== undefined ? hit.objectHit.cellIndex : -1
        }
        onHoveredChanged: if (!hovered) graph.hoveredIndex = -1
    }
    TapHandler {
        // 跟隨視角:點兩下回到預設的距離與位置
        enabled: graph.follow
        onDoubleTapped: { graph.zoom = 1; graph.pan = Qt.vector3d(0, 0, 0) }
    }
    TapHandler {
        enabled: !graph.follow
        onTapped: function (eventPoint) {
            var hit = view.pick(eventPoint.position.x, eventPoint.position.y)
            var file = hit.objectHit && hit.objectHit.cellIndex !== undefined ? hit.objectHit.cellIndex : -1
            var n = file >= 0 && graph.cellsOn ? graph.cellCounts[file] : undefined
            var best = -1, near = 15
            if (n !== undefined)
                for (var k = 0; k < n; k++) {
                    if (graph.pickedCell >= 0 && !graph.cellFocus.cells[file + ":" + k])
                        continue
                    var at = graph.project(graph.cellAt(file, k, n))
                    var d = Math.sqrt(Math.pow(at.x - eventPoint.position.x, 2) + Math.pow(at.y - eventPoint.position.y, 2))
                    if (d < near) { near = d; best = k }
                }
            if (best >= 0)
                graph.pickCell(file, best)
            else
                graph.pick(file)
        }
    }

    // ---- 群的名稱 ----
    Repeater {
        model: graph.follow || graph.compact ? [] : (Backend.neuroGroups[graph.layoutMode] || []).slice(0, 14)
        delegate: Column {
            id: tag
            required property var modelData
            readonly property vector3d at: graph.project(graph.warp(modelData.x * graph.unit, modelData.y * graph.unit, modelData.z * graph.unit))
            x: at.x - width / 2
            y: at.y - height
            opacity: graph.t > 0.85 && graph.picked < 0 ? 1 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                // 依功能、依嚴重度的群組名稱是後端給的中文標籤:換成介面語言(依結構時是資料夾名稱,原樣;
                // 根目錄的檔案那一組「(根目錄)」由後端換成介面語言,見 Backend.neuroGroups)
                text: graph.layoutMode === "structure" ? tag.modelData.label : Constants.tx(tag.modelData.label)
                font.pixelSize: graph.layoutMode === "structure" ? Constants.sizeTiny : Constants.sizeSmall
                font.weight: graph.layoutMode === "structure" ? Font.Normal : Font.Bold
                font.family: graph.layoutMode === "structure" ? Constants.codeFamily : Constants.textFamily
                color: graph.layoutMode === "severity" && tag.modelData.key !== ""
                       ? graph.severityTone(tag.modelData.key)
                       : graph.layoutMode === "structure" ? Constants.inkMuted : Constants.ink
            }
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: graph.layoutMode !== "structure"
                text: Constants.plural(qsTr("%1 個檔案").arg(tag.modelData.count))
                color: Constants.inkFaint
                font.pixelSize: 11
            }
        }
    }

    // ---- 全部檔案的名稱(按「顯示名稱」才有)----
    Repeater {
        model: graph.showNames && !graph.follow && !graph.compact ? Math.min(graph.info.length, 140) : 0
        delegate: Txt {
            required property int index
            readonly property vector3d at: graph.project(graph.pointAt(index))
            visible: graph.picked !== index && graph.hoveredIndex !== index && !graph.dimmed(index) && at.z > 0
            x: at.x - width / 2
            y: at.y + 10
            text: graph.info[index] ? graph.info[index].label : ""
            color: Constants.inkMuted
            font.family: Constants.codeFamily
            font.pixelSize: 10
        }
    }
    // ---- 選取的檔案裡每個函式的名稱 ----
    Repeater {
        model: graph.showNames && graph.picked >= 0 && graph.pickedCell < 0 && graph.cellsOn && graph.settled ? Math.min(graph.pickedNames.length, 60) : 0
        delegate: Txt {
            required property int index
            readonly property vector3d at: graph.project(graph.cellAt(graph.picked, index, graph.cellCounts[graph.picked] || 1))
            x: at.x + 6
            y: at.y - 6
            text: graph.pickedNames[index] ? graph.pickedNames[index].name : ""
            color: graph.pickedNames[index] && graph.pickedNames[index].issues > 0 ? Constants.high : Constants.ink
            font.family: Constants.codeFamily
            font.pixelSize: 10
        }
    }

    // ---- 選到的函式和跟它有關的函式:名稱 ----
    Repeater {
        model: graph.pickedCell >= 0 && graph.settled ? graph.cellFocus.list.slice(0, 60) : []
        delegate: Rectangle {
            required property var modelData
            readonly property vector3d at: graph.project(graph.cellAt(modelData.i, modelData.k, graph.cellCounts[modelData.i] || 1))
            x: at.x + 8
            y: at.y - height / 2
            width: cellLabel.implicitWidth + 12
            height: 20
            radius: 10
            color: modelData.chosen ? Constants.primarySoft : Constants.raised
            border.width: 1
            border.color: modelData.chosen ? Constants.primary : Constants.line
            Txt {
                id: cellLabel
                anchors.centerIn: parent
                text: graph.cellName(modelData.i, modelData.k)
                      + (modelData.i !== graph.picked && graph.info[modelData.i] ? "  " + graph.info[modelData.i].label : "")
                font.family: Constants.codeFamily
                font.pixelSize: 10
                color: modelData.chosen ? Constants.primaryStrong : Constants.ink
            }
        }
    }

    // ---- 節點的名稱:正在檢查的、選取的、滑鼠指到的 ----
    Repeater {
        model: {
            var out = []
            if (graph.compact) return out                  // 小視窗裡不放名稱,會把圖蓋住
            // 跟隨視角左上角已經寫了正在處理的檔案:不再在節點旁邊標「正在檢查…」(會蓋住「用到幾個檔案」那一行)
            if (graph.focusIndex >= 0 && !graph.follow) out.push(graph.focusIndex)
            if (!graph.follow && graph.picked >= 0 && out.indexOf(graph.picked) < 0) out.push(graph.picked)
            if (graph.hoveredIndex >= 0 && out.indexOf(graph.hoveredIndex) < 0) out.push(graph.hoveredIndex)
            return out
        }
        delegate: Rectangle {
            objectName: "nameTag"
            required property int modelData
            readonly property var node: graph.info[modelData] || ({ "label": "", "size": 0.3, "path": "" })
            readonly property vector3d at: graph.project(graph.pointAt(modelData))
            x: Math.max(8, Math.min(graph.width - width - 8, at.x - width / 2))
            y: at.y - height - 16
            width: Math.min(graph.width - 16, nameText.implicitWidth + 18)
            height: 24
            radius: 12
            color: Constants.raised
            border.width: 1
            border.color: modelData === graph.picked ? Constants.primary : Constants.line
            visible: node.label !== ""
            Txt {
                id: nameText
                anchors.centerIn: parent
                width: Math.min(implicitWidth, parent.width - 18)
                elide: Text.ElideMiddle
                text: graph.scanning && modelData === graph.focusIndex ? qsTr("正在檢查 %1").arg(parent.node.path)
                                                                       : parent.node.path
                font.family: Constants.codeFamily
                font.pixelSize: 11
            }
        }
    }

    // ---- 跟隨視角:正在檢查的檔案和它連到幾個檔案 ----
    Column {
        visible: graph.follow
        x: 16
        y: 14 + graph.topInset
        spacing: 3
        Txt {
            text: graph.focusIndex >= 0 ? qsTr("正在處理") : qsTr("等待下一個檔案")
            color: Constants.inkMuted
            font.pixelSize: Constants.sizeTiny
        }
        Txt {
            width: graph.width - 32
            elide: Text.ElideMiddle
            visible: graph.focusIndex >= 0
            text: graph.focusIndex >= 0 && graph.info[graph.focusIndex] ? graph.info[graph.focusIndex].path : ""
            font.family: Constants.codeFamily
            font.pixelSize: Constants.sizeSmall
            font.weight: Font.DemiBold
        }
        Txt {
            objectName: "followUses"
            visible: graph.focusIndex >= 0 && graph.info[graph.focusIndex] !== undefined
            color: Constants.inkFaint
            font.pixelSize: 11
            width: graph.width - 40
            wrapMode: Text.WordWrap
            lineHeight: 1.35
            text: graph.focusIndex >= 0 && graph.info[graph.focusIndex]
                  ? Constants.plural(qsTr("用到 %1 個檔案,被 %2 個檔案用到")
                        .arg(graph.info[graph.focusIndex].dependsOn).arg(graph.info[graph.focusIndex].usedBy)) : ""
        }
    }

    // ---- 左上:搜尋與篩選 ----
    Column {
        id: finder
        visible: graph.tools && !graph.follow && graph.info.length > 0
        x: 16
        y: 14 + graph.topInset
        width: 320
        spacing: 8

        Field {
            id: searchField
            width: parent.width
            placeholderText: qsTr("搜尋檔案、資料夾或函式名稱")
            onTextChanged: { graph.filterText = text; graph.symbolHits = text.length >= 2 ? Backend.searchSymbols(text) : [] }
            onAccepted: {
                if (graph.matches.length > 0)
                    graph.pick(graph.matches[0])
                else if (graph.hiddenHits.rows.length > 0)
                    graph.showHidden([graph.hiddenHits.rows[0].path], graph.hiddenHits.rows[0].path)
            }
        }
        Flow {
            // 不要伸到右邊那一排工具底下(視窗窄的時候「散開」會蓋住篩選按鈕):放不下就換行
            width: toolRow.visible && !toolRow.below ? Math.max(parent.width, Math.min(parent.width + 80, toolRow.x - finder.x - 12))
                                                     : parent.width + 80
            spacing: 6
            Repeater {
                model: [
                    { "key": "", "label": qsTr("全部") }, { "key": "issues", "label": qsTr("有問題") },
                    { "key": "critical", "label": qsTr("嚴重") }, { "key": "high", "label": qsTr("高") },
                    { "key": "medium", "label": qsTr("中") }, { "key": "low", "label": qsTr("低") },
                    { "key": "core", "label": qsTr("核心檔案") }
                ]
                delegate: AbstractButton {
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: chip.modelData.label
                    id: chip
                    required property var modelData
                    readonly property bool on: graph.filterKind === modelData.key
                    visible: !graph.scanning || modelData.key === "" || modelData.key === "core"
                    implicitWidth: chipText.implicitWidth + 20
                    implicitHeight: 26
                    hoverEnabled: true
                    background: Rectangle {
                        radius: 13
                        color: chip.on ? Constants.thumb : chip.hovered ? Constants.hover : Constants.raised
                        border.width: chip.visualFocus ? 2 : 1
                        border.color: chip.visualFocus ? Constants.focus : chip.on ? Constants.primary : Constants.line
                        Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                    }
                    contentItem: Txt {
                        id: chipText
                        text: chip.modelData.label
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        font.pixelSize: Constants.sizeTiny
                        color: chip.on ? Constants.ink : Constants.inkMuted
                    }
                    onClicked: graph.filterKind = modelData.key
                }
            }
        }
        // 符合的檔案:每一列有「它匯入幾個」和「被幾個匯入」,點一個就選到它
        Rectangle {
            visible: graph.filtering
            width: parent.width
            height: Math.min(300, resultList.contentHeight + 58 + (showHiddenButton.visible ? 34 : 0))
            radius: Constants.radius + 2
            color: Constants.raised
            border.width: 1
            border.color: Constants.line
            clip: true
            Txt {
                x: 12
                y: 9
                color: Constants.inkFaint
                font.pixelSize: 11
                width: parent.width - 24
                elide: Text.ElideRight
                text: graph.matchTotal === 0 ? qsTr("沒有符合的檔案")
                    : graph.hiddenHits.total > 0 ? Constants.plural(qsTr("符合 %1 個檔案,%2 個沒有畫出來").arg(graph.matchTotal).arg(graph.hiddenHits.total))
                    : graph.matches.length >= 80 ? qsTr("符合的檔案很多,先列出 80 個")
                    : Constants.plural(qsTr("符合 %1 個檔案").arg(graph.matches.length))
            }
            ActionButton {
                id: showHiddenButton
                objectName: "showHiddenMatches"
                visible: graph.hiddenHits.total > 0
                x: 12
                y: 28
                implicitHeight: 28
                glyph: Constants.icoGraph
                text: qsTr("把沒畫出來的也畫出來")
                onClicked: {
                    var rows = graph.hiddenHits.rows, paths = []
                    for (var i = 0; i < rows.length; i++)
                        paths.push(rows[i].path)
                    graph.showHidden(paths, graph.matches.length === 0 && rows.length > 0 ? rows[0].path : "")
                }
            }
            Row {
                visible: graph.matchTotal > 0
                anchors.right: parent.right
                anchors.rightMargin: 14
                y: showHiddenButton.visible ? 64 : 30
                spacing: 0
                Repeater {
                    model: [qsTr("匯入"), qsTr("被匯入"), qsTr("問題")]
                    delegate: Txt {
                        required property string modelData
                        width: 44
                        horizontalAlignment: Text.AlignRight
                        text: modelData
                        color: Constants.inkFaint
                        font.pixelSize: 10
                    }
                }
            }
            ListView {
                id: resultList
                anchors.fill: parent
                anchors.topMargin: showHiddenButton.visible ? 82 : 48
                anchors.bottomMargin: 6
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                model: graph.matchRows
                delegate: AbstractButton {
                    Accessible.role: Accessible.ListItem
                    Accessible.name: hit.node.path
                    id: hit
                    required property var modelData
                    readonly property bool drawn: modelData.i >= 0           // 沒畫出來的檔案:點了先畫出來再選到它
                    readonly property var node: (drawn ? graph.info[modelData.i] : modelData.f)
                                                || ({ "path": "", "issues": 0, "severity": "", "usedBy": 0, "dependsOn": 0 })
                    width: ListView.view.width
                    height: 28
                    hoverEnabled: true
                    ToolTip.visible: !drawn && hovered
                    ToolTip.text: qsTr("沒有畫在圖上:點一下畫出來")
                    background: Rectangle {
                        color: hit.drawn && hit.modelData.i === graph.picked ? Constants.selected : hit.hovered ? Constants.hover : "transparent"
                    }
                    contentItem: Item {
                        opacity: hit.drawn ? 1 : 0.72
                        Rectangle {
                            x: 12
                            anchors.verticalCenter: parent.verticalCenter
                            width: 8; height: 8; radius: 4
                            color: hit.drawn ? graph.depColor(hit.node.usedBy) : "transparent"
                            border.width: hit.drawn ? 0 : 1
                            border.color: Constants.inkFaint
                        }
                        Txt {
                            x: 28
                            width: parent.width - 28 - 146
                            anchors.verticalCenter: parent.verticalCenter
                            text: hit.node.path
                            elide: Text.ElideMiddle
                            font.family: Constants.codeFamily
                            font.pixelSize: 11
                        }
                        Row {
                            anchors.right: parent.right
                            anchors.rightMargin: 14
                            anchors.verticalCenter: parent.verticalCenter
                            Repeater {
                                model: [
                                    { "n": hit.node.dependsOn, "tone": Constants.inkMuted },
                                    { "n": hit.node.usedBy, "tone": Constants.ink },
                                    { "n": hit.node.issues,
                                      "tone": hit.node.issues > 0 ? graph.severityTone(hit.node.severity) : Constants.inkGhost }
                                ]
                                delegate: Text {
                                    required property var modelData
                                    width: 44
                                    horizontalAlignment: Text.AlignRight
                                    text: modelData.n
                                    font.family: Constants.numberFamily
                                    font.pixelSize: 12
                                    color: modelData.tone
                                }
                            }
                        }
                    }
                    onClicked: drawn ? graph.pick(modelData.i) : graph.showHidden([node.path], node.path)
                }
            }
        }
    }

    // ---- 左邊第二塊:函式。選了檔案時列出它的函式;沒有選檔案、但搜尋字符合函式名稱時列出那些函式 ----
    Rectangle {
        id: cellPanel
        readonly property bool ofFile: graph.picked >= 0 && graph.pickedNames.length > 0
        readonly property var rows: ofFile ? graph.pickedNames : graph.symbolHits
        visible: graph.tools && !graph.follow && graph.cellsOn && rows.length > 0
        x: 16
        anchors.top: finder.bottom
        anchors.topMargin: 8
        width: 320
        height: Math.min(Math.max(150, graph.height - finder.y - finder.height - 150), cellList.contentHeight + 62 + (ofFile ? 34 : 0))
        radius: Constants.radius + 2
        color: Constants.raised
        border.width: 1
        border.color: Constants.line
        clip: true
        Txt {
            x: 12
            y: 9
            width: parent.width - 24
            elide: Text.ElideMiddle
            color: Constants.inkFaint
            font.pixelSize: 11
            text: cellPanel.ofFile ? Constants.plural(qsTr("%1 的 %2 個函式與類別").arg(graph.info[graph.picked].label).arg(cellPanel.rows.length))
                                   : Constants.plural(qsTr("名稱符合的函式 %1 個").arg(cellPanel.rows.length))
        }
        Txt {
            x: 12
            y: 28
            width: parent.width - 24
            wrapMode: Text.WordWrap
            color: graph.pickedCell >= 0 ? Constants.primaryStrong : Constants.inkFaint
            font.pixelSize: 11
            text: graph.pickedCell >= 0
                  ? Constants.plural(qsTr("只顯示 %1:它呼叫 %2 個函式,被 %3 個函式呼叫。再點一次取消。")
                        .arg(graph.cellName(graph.picked, graph.pickedCell)).arg(graph.cellFocus.out).arg(graph.cellFocus.into))
                  : qsTr("點一個函式,圖上只留它和跟它有呼叫關係的函式。")
        }
        Row {
            visible: cellPanel.ofFile
            x: 12
            y: graph.pickedCell >= 0 ? 64 : 48
            spacing: 6
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("只散開這個檔案")
                font.pixelSize: 11
                color: Constants.inkMuted
            }
            Slider {
                width: 150
                anchors.verticalCenter: parent.verticalCenter
                from: 1
                to: 12
                value: graph.fileSpread[graph.picked] || 1
                onMoved: graph.setFileSpread(graph.picked, value)
            }
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: "×" + (graph.fileSpread[graph.picked] || 1).toFixed(1)
                font.family: Constants.numberFamily
                font.pixelSize: 11
                color: Constants.inkMuted
            }
        }
        ListView {
            id: cellList
            anchors.fill: parent
            anchors.topMargin: (graph.pickedCell >= 0 ? 66 : 50) + (cellPanel.ofFile ? 34 : 0)
            anchors.bottomMargin: 6
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: cellPanel.rows
            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: cellHit.modelData.name
                id: cellHit
                required property var modelData
                required property int index
                readonly property int node: cellPanel.ofFile ? graph.picked : modelData.node
                readonly property int cell: cellPanel.ofFile ? index : modelData.k
                readonly property bool on: graph.picked === node && graph.pickedCell === cell
                width: ListView.view.width
                height: cellPanel.ofFile ? 26 : 38
                hoverEnabled: true
                background: Rectangle {
                    color: cellHit.on ? Constants.selected : cellHit.hovered ? Constants.hover : "transparent"
                }
                contentItem: Item {
                    Rectangle {
                        x: 12
                        y: 9
                        width: 8; height: 8
                        rotation: 45
                        color: cellHit.modelData.issues > 0 ? Constants.high : Constants.cyanSoft
                    }
                    Txt {
                        x: 28
                        y: 4
                        width: parent.width - 28 - 46
                        text: cellHit.modelData.name
                        elide: Text.ElideRight
                        font.family: Constants.codeFamily
                        font.pixelSize: 11
                        color: cellHit.on ? Constants.primaryStrong : Constants.ink
                    }
                    Txt {
                        visible: !cellPanel.ofFile
                        x: 28
                        y: 20
                        width: parent.width - 40
                        text: cellHit.modelData.path || ""
                        elide: Text.ElideMiddle
                        color: Constants.inkFaint
                        font.family: Constants.codeFamily
                        font.pixelSize: 10
                    }
                    Txt {
                        anchors.right: parent.right
                        anchors.rightMargin: 14
                        y: 4
                        visible: cellHit.modelData.issues > 0
                        text: Constants.plural(qsTr("%1 個問題").arg(cellHit.modelData.issues))
                        color: Constants.high
                        font.pixelSize: 10
                    }
                }
                onClicked: {
                    if (cellHit.on)
                        graph.pickedCell = -1
                    else
                        graph.pickCell(cellHit.node, cellHit.cell)
                }
            }
        }
    }

    // ---- 右上第二排:散開、連線多寡、名稱、檔案顏色 ----
    Row {
        id: toolRow
        visible: graph.tools && !graph.follow && graph.info.length > 0
        anchors.right: parent.right
        anchors.rightMargin: 16 + graph.rightInset
        // 視窗窄、這一排會蓋到左邊的搜尋與篩選時,改放到篩選下面
        readonly property bool below: x < finder.x + finder.width + 12
        y: below ? finder.y + finder.height + 8 : 56 + graph.topInset
        spacing: 8
        // 名稱、滑桿、倍數排成一列:名稱翻成英文(Spread out)變長時,滑桿跟著往右,把手不會壓到字
        Rectangle {
            visible: !graph.scanning
            width: spreadRow.implicitWidth + 24
            height: 34
            radius: Constants.radius
            color: Constants.raised
            border.width: 1
            border.color: Constants.line
            Row {
                id: spreadRow
                x: 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                Txt {
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("散開")
                    font.weight: Font.Bold
                }
                Slider {
                    id: spreadSlider
                    width: 160
                    anchors.verticalCenter: parent.verticalCenter
                    from: 1
                    to: 40
                    value: graph.spread
                    onMoved: graph.spread = value
                }
                Txt {
                    width: 40
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignRight
                    text: "×" + graph.spread.toFixed(1)
                    color: Constants.inkMuted
                    font.family: Constants.numberFamily
                }
            }
        }
        ActionButton {
            glyph: Constants.icoLines
            implicitHeight: 34
            visible: !graph.scanning
            primary: linePanel.opened
            text: qsTr("線") + (graph.lineHidden > 0 ? Constants.plural(qsTr("(關了 %1 種)").arg(graph.lineHidden)) : "")
            onClicked: linePanel.opened ? linePanel.close() : linePanel.open()
            LinePanel { id: linePanel; y: parent.height + 6; x: parent.width - width }
        }
        ActionButton {
            glyph: Constants.icoFilter
            implicitHeight: 34
            visible: graph.cellsOn
            text: graph.linksPerPair > 2 ? qsTr("線少一點") : qsTr("顯示全部的線")
            onClicked: graph.linksPerPair = graph.linksPerPair > 2 ? 2 : 100000
        }
        ActionButton {
            glyph: Constants.icoNames
            implicitHeight: 34
            visible: !graph.scanning
            text: graph.showNames ? qsTr("隱藏名稱") : qsTr("顯示名稱")
            onClicked: graph.showNames = !graph.showNames
        }
        ActionButton {
            glyph: Constants.icoColor
            implicitHeight: 34
            visible: graph.cellsOn
            text: graph.fileTint ? qsTr("關掉檔案顏色") : qsTr("顯示檔案顏色")
            onClicked: graph.fileTint = !graph.fileTint
        }
        ActionButton {
            glyph: Constants.icoCells
            implicitHeight: 34
            visible: !graph.scanning && graph.symbolRows.length > 0
            text: graph.showCells ? qsTr("只看檔案") : qsTr("顯示函式")
            onClicked: graph.showCells = !graph.showCells
        }
    }

    // ---- 右上:排法(「問題集中在哪」)與回到全景 ----
    Row {
        visible: graph.tools && !graph.follow && graph.info.length > 0
        anchors.right: parent.right
        anchors.rightMargin: 16 + graph.rightInset
        y: 14 + graph.topInset
        spacing: 8
        ActionButton {
            glyph: Constants.icoFocus
            implicitHeight: 34
            visible: graph.scanning && graph.showTrackButton
            primary: graph.track
            text: graph.track ? qsTr("鎖定檢測中:開") : qsTr("鎖定檢測中")
            onClicked: graph.track = !graph.track
        }
        ActionButton {
            glyph: Constants.icoFit
            implicitHeight: 34
            text: qsTr("回到全景")
            visible: graph.picked >= 0 || graph.zoom !== 1 || Math.abs(graph.spread - 5) > 0.01 || graph.pan.length() > 0.5
            onClicked: { graph.pick(-1); graph.zoom = 1; graph.spread = 5; graph.fileSpread = ({}) }
        }
        Segmented {
            visible: !graph.scanning
            segmentWidth: 104
            options: [
                { "key": "structure", "label": qsTr("依架構") },
                { "key": "category", "label": qsTr("依問題類型") },
                { "key": "severity", "label": qsTr("依嚴重度") }
            ]
            value: graph.mode
            onChosen: function (key) { graph.mode = key }
        }
    }

    // ---- 右側:選取的檔案。先列出它的問題,看完再決定要不要跳過去 ----
    Rectangle {
        id: card
        readonly property var node: !graph.follow && graph.picked >= 0 && graph.info[graph.picked]
                                    ? graph.info[graph.picked] : null
        readonly property var issues: node !== null && !graph.scanning ? Backend.fileIssues(node.path) : []
        visible: node !== null
        anchors.right: parent.right
        anchors.rightMargin: 16 + graph.rightInset
        y: (graph.tools ? 102 : 14) + graph.topInset
        width: 320
        height: Math.min(graph.height - y - 16, cardBody.height + 28)
        radius: Constants.cardRadius
        color: Constants.raised
        border.width: 1
        border.color: Constants.line
        clip: true

        Column {
            id: cardBody
            x: 16
            y: 14
            width: parent.width - 32
            spacing: 10

            Txt {
                width: parent.width
                text: card.node ? card.node.label : ""
                elide: Text.ElideRight
                font.pixelSize: Constants.sizeLead
                font.weight: Font.Bold
            }
            Txt {
                width: parent.width
                text: card.node ? card.node.path : ""
                wrapMode: Text.WrapAnywhere
                color: Constants.inkMuted
                font.family: Constants.codeFamily
                font.pixelSize: 11
            }
            Grid {
                columns: 2
                columnSpacing: 22
                rowSpacing: 8
                Repeater {
                    model: card.node ? [
                        { "n": card.node.usedBy, "label": qsTr("個檔案匯入它"), "tone": graph.depColor(card.node.usedBy) },
                        { "n": card.node.dependsOn, "label": qsTr("個檔案被它匯入"), "tone": Constants.ink },
                        { "n": card.node.loc, "label": qsTr("行", "", card.node.loc), "tone": Constants.ink },
                        { "n": card.node.issues, "label": qsTr("個問題", "", card.node.issues),
                          "tone": card.node.issues > 0 ? graph.severityTone(card.node.severity) : Constants.ink }
                    ] : []
                    delegate: Row {
                        required property var modelData
                        spacing: 6
                        Text {
                            textFormat: Text.PlainText
                            text: modelData.n
                            font.family: Constants.numberFamily
                            font.pixelSize: 20
                            font.weight: Font.DemiBold
                            color: modelData.tone
                        }
                        Txt {
                            anchors.baseline: parent.children[0].baseline
                            text: modelData.label
                            color: Constants.inkMuted
                            font.pixelSize: Constants.sizeTiny
                        }
                    }
                }
            }
            Txt {
                width: parent.width
                visible: card.node !== null && card.node.core
                wrapMode: Text.WordWrap
                color: Constants.inkMuted
                font.pixelSize: Constants.sizeTiny
                text: qsTr("核心檔案:很多檔案依賴它,改它的影響範圍大。")
            }
            // 這個檔案的問題:點一個直接看那個問題
            Column {
                width: parent.width
                spacing: 2
                visible: card.issues.length > 0
                Txt {
                    text: qsTr("這個檔案的問題")
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                }
                Repeater {
                    model: card.issues.slice(0, 8)
                    delegate: AbstractButton {
                        Accessible.role: Accessible.ListItem
                        Accessible.name: issueRow.modelData.title
                        id: issueRow
                        required property var modelData
                        width: cardBody.width
                        height: Math.max(26, issueText.implicitHeight + 8)
                        hoverEnabled: true
                        background: Rectangle {
                            radius: 6
                            color: issueRow.hovered ? Constants.hover : "transparent"
                        }
                        contentItem: Item {
                            Txt {
                                id: severityText
                                y: 4
                                width: Math.max(30, implicitWidth)       // 英文的 Medium 比兩個中文字寬:不能固定 30,會壓到標題
                                text: Constants.tx(issueRow.modelData.severityLabel)
                                font.pixelSize: Constants.sizeTiny
                                font.weight: Font.Bold
                                color: graph.severityTone(issueRow.modelData.severity)
                            }
                            Txt {
                                id: issueText
                                x: severityText.width + 6
                                y: 4
                                width: parent.width - x
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeTiny
                                text: qsTr("%1(第 %2 行)").arg(issueRow.modelData.title).arg(issueRow.modelData.line)
                            }
                        }
                        onClicked: Backend.showFinding(modelData.fingerprint)
                    }
                }
                Txt {
                    visible: card.issues.length > 8
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    text: qsTr("還有 %1 個。").arg(card.issues.length - 8)
                }
            }
            ActionButton {
                glyph: Constants.icoTabFindings
                width: parent.width
                visible: !graph.scanning
                enabled: card.node !== null && card.node.issues > 0
                text: card.node !== null && card.node.issues > 0 ? qsTr("看這個檔案的全部問題") : qsTr("這個檔案沒有問題")
                onClicked: Backend.showFile(card.node.path)
            }
        }
    }

    // ---- 左下:圖例。有一塊不透明的底板,文字不會和後面的線與檔案名稱疊在一起;按「圖例」可以收起來 ----
    AbstractButton {
        id: legendToggle
        visible: !graph.follow && !graph.compact && graph.info.length > 0
        x: 16
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 14
        height: 30
        leftPadding: 12
        rightPadding: 12
        hoverEnabled: true
        Accessible.name: graph.legendOpen ? qsTr("收起圖例") : qsTr("展開圖例")
        onClicked: graph.legendOpen = !graph.legendOpen
        background: Rectangle {
            radius: 15
            color: legendToggle.hovered ? Constants.hover : Constants.glass
            border.width: legendToggle.visualFocus ? 2 : 1
            border.color: legendToggle.visualFocus ? Constants.focus : graph.legendOpen ? Constants.tint(Constants.primary, 0.5) : Constants.line
        }
        contentItem: Row {
            spacing: 6
            Icon { anchors.verticalCenter: parent.verticalCenter; glyph: Constants.icoLegend; size: 12; color: graph.legendOpen ? Constants.primary : Constants.inkMuted }
            Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("圖例"); font.pixelSize: Constants.sizeTiny; color: graph.legendOpen ? Constants.ink : Constants.inkMuted }
        }
    }
    Rectangle {
        visible: legendColumn.visible
        x: 10
        y: legendColumn.y - 12
        width: legendColumn.width + 24
        height: legendColumn.height + 22
        radius: Constants.radius + 4
        // 不透明:「顯示名稱」時後面的檔案名稱不會透出來,和圖例的字疊在一起
        color: Constants.card
        border.width: 1
        border.color: Constants.tint(Constants.primary, 0.14)
    }
    Column {
        id: legendColumn
        visible: !graph.follow && !graph.compact && graph.info.length > 0 && graph.legendOpen
        x: 22
        anchors.bottom: legendToggle.top
        anchors.bottomMargin: 18
        spacing: 9

        // 節點的顏色:依賴它的檔案數,從少到多
        Row {
            spacing: 8
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("節點顏色:被幾個檔案依賴")
                color: Constants.inkMuted
                font.pixelSize: 11
            }
            Txt { anchors.verticalCenter: parent.verticalCenter; text: "0"; color: Constants.inkFaint; font.pixelSize: 11 }
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 150
                height: 6
                radius: 3
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: graph.ramp[0] }
                    GradientStop { position: 0.333; color: graph.ramp[1] }
                    GradientStop { position: 0.667; color: graph.ramp[2] }
                    GradientStop { position: 1; color: graph.ramp[3] }
                }
            }
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: graph.mostUsed
                color: Constants.inkFaint
                font.pixelSize: 11
            }
        }
        // 外環:一個等級一圈
        Row {
            spacing: 4
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                rightPadding: 6
                text: graph.scanning ? qsTr("外環:檢查中發現問題") : qsTr("外環:一個等級一圈")
                color: Constants.inkMuted
                font.pixelSize: 11
            }
            Repeater {
                model: graph.scanning ? [{ "key": "ringScan", "tone": Constants.high, "label": qsTr("發現問題"), "shape": "ring" }]
                                      : [{ "key": "ringLow", "tone": Constants.lowBright, "label": qsTr("低"), "shape": "ring" },
                                         { "key": "ringMedium", "tone": Constants.medium, "label": qsTr("中"), "shape": "ring" },
                                         { "key": "ringHigh", "tone": Constants.high, "label": qsTr("高"), "shape": "ring" },
                                         { "key": "ringCritical", "tone": Constants.critical, "label": qsTr("嚴重"), "shape": "ring" },
                                         { "key": "ringNone", "tone": Constants.inkFaint, "label": qsTr("沒有外環"), "shape": "none" }]
                delegate: legendKey
            }
        }
        Row {
            spacing: 4
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                rightPadding: 6
                text: qsTr("線:")
                color: Constants.inkMuted
                font.pixelSize: 11
            }
            Repeater {
                model: [{ "key": "lineFunction", "tone": Constants.linkNormal, "label": qsTr("功能關聯"), "shape": "line" },
                        { "key": "lineData", "tone": graph.linkData, "label": qsTr("資料流關聯"), "shape": "line" },
                        { "key": "lineBoth", "tone": graph.linkBoth, "label": qsTr("兩種都有"), "shape": "line" },
                        { "key": "lineCycle", "tone": Constants.linkCycle, "label": qsTr("循環依賴"), "shape": "line" },
                        { "key": "lineRisk", "tone": Constants.linkRisk, "label": qsTr("依賴到高風險的檔案"), "shape": "line" },
                        { "key": "lineMesh", "tone": Constants.linkMesh, "label": qsTr("同一層的相鄰檔案"), "shape": "line" },
                        { "key": "node", "tone": graph.ramp[2], "label": qsTr("節點"), "shape": "dot" }]
                delegate: legendKey
            }
        }
        Txt {
            color: Constants.inkFaint
            font.pixelSize: 11
            text: qsTr("點任何一項看說明。左鍵旋轉,右鍵移動,滾輪縮放,點節點選取。")
        }
    }

    // 圖例的每一項:可以按,按了在上方說明
    property string explainKey: ""
    readonly property var explainText: ({
        "lineFunction": [qsTr("功能關聯(藍色)"), qsTr("一個檔案用到另一個檔案的功能:它匯入了那個檔案,或它的函式呼叫了那個檔案的函式。這條線回答的是「改了這個檔案,誰可能跟著壞」。打開「顯示函式」時,線會從呼叫的函式畫到被呼叫的函式。只代表程式之間有相依,不代表有資料傳過去。")],
        "lineData": [qsTr("資料流關聯(綠色)"), qsTr("資料在這兩個檔案之間流動,但它們沒有直接匯入對方。最常見的情況:一個檔案把資料寫進某張資料表,另一個檔案從同一張表讀出來。這條線回答的是「這裡寫錯的資料,會在哪裡被讀到」。從程式裡的 SQL 與 ORM 模型推出來,執行時才組出來的資料表名稱看不到;只有 Python。")],
        "lineBoth": [qsTr("兩種都有(紫色)"), qsTr("這兩個檔案既有功能關聯、也有資料流關聯:一個檔案呼叫另一個檔案的函式,而且這些函式在處理外部來的資料或讀寫資料表。兩種線疊在一起會分不出來,所以用另一種顏色。這種線通常是專案裡最重要的路徑:外部的資料就是沿著它進到資料庫的。")],
        "lineCycle": [qsTr("循環依賴(桃紅色)"), qsTr("A 匯入 B,B 又(直接或繞一圈)匯入 A。這些檔案沒辦法分開測試、分開修改,改其中一個常常要一起改另一個,載入順序不對時也可能在啟動時出錯。")],
        "lineRisk": [qsTr("依賴到高風險的檔案(橘色)"), qsTr("線的另一端是有「嚴重」或「高」等級問題的檔案。依賴它的檔案會間接受到影響:例如那個檔案有 SQL 注入,呼叫它的每個地方都要確認傳進去的值。")],
        "lineMesh": [qsTr("同一層的相鄰檔案(青色的細線)"), qsTr("只是把球面上相鄰的節點連起來,讓人看得出這是一個球面、哪些檔案在同一層(被依賴的程度相近)。它不代表兩個檔案之間有任何關係。")],
        "node": [qsTr("節點"), qsTr("一個節點是一個檔案。顏色:被越多檔案依賴越偏黃白,沒人依賴的偏藍。大小:行數越多越大。位置:越靠近球心,被越多檔案依賴。透明的球裡面的小點是這個檔案的函式與類別,橘色的小點是有問題的函式。")],
        "ringLow": [qsTr("外環:低(灰白色,最裡面那一圈)"), qsTr("這個檔案有「低」等級的問題:多半是寫法或維護性的問題,不會直接造成錯誤或漏洞。每一個等級是一圈,由內到外是低、中、高、嚴重;檔案有幾種等級的問題就有幾圈。")],
        "ringMedium": [qsTr("外環:中(黃色,第二圈)"), qsTr("這個檔案有「中」等級的問題:在特定情況下會出錯,或是容易出錯的寫法,例如沒有時區的時間、吞掉例外、除以長度前沒有檢查是不是空的。")],
        "ringHigh": [qsTr("外環:高(橘色,第三圈)"), qsTr("這個檔案有「高」等級的問題:很可能造成錯誤或被利用,例如使用了未定義的名稱、外部輸入直接當成檔案路徑、索引會超出範圍。")],
        "ringCritical": [qsTr("外環:嚴重(紅色,最外面那一圈)"), qsTr("這個檔案有「嚴重」等級的問題:可以直接被利用,或一執行就會失敗,例如 SQL 注入、把外部輸入當成指令或程式碼執行、語法錯誤。應該最先處理。")],
        "ringNone": [qsTr("沒有外環"), qsTr("這次檢測在這個檔案沒有發現問題。這不等於它沒有問題:只代表這次用的檢查都沒有報。可信度頁會列出這次的檢測方式查了什麼、沒查什麼。")],
        "ringScan": [qsTr("外環:檢查中發現問題"), qsTr("檢測還在進行。有外環的檔案是目前為止已經發現問題的;等級要等檢測結束才分得出來。")]
    })
    Component {
        id: legendKey
        AbstractButton {
            Accessible.role: Accessible.RadioButton
            Accessible.name: keyItem.modelData.label
            id: keyItem
            required property var modelData
            readonly property bool on: graph.explainKey === modelData.key
            height: 22
            width: keyRow.width + 12
            hoverEnabled: true
            onClicked: graph.explainKey = on ? "" : modelData.key
            background: Rectangle {
                radius: 4
                color: keyItem.on ? Constants.chipOn : keyItem.hovered ? Constants.chipHover : "transparent"
                border.width: keyItem.on || keyItem.visualFocus ? 1 : 0
                border.color: keyItem.modelData.tone
            }
            contentItem: Item {
                Row {
                    id: keyRow
                    x: 6
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 5
                    Rectangle {
                        visible: keyItem.modelData.shape !== "none"
                        anchors.verticalCenter: parent.verticalCenter
                        width: keyItem.modelData.shape === "line" ? 16 : 12
                        height: keyItem.modelData.shape === "line" ? 2 : 12
                        radius: keyItem.modelData.shape === "line" ? 1 : 6
                        color: keyItem.modelData.shape === "ring" ? Qt.rgba(keyItem.modelData.tone.r, keyItem.modelData.tone.g, keyItem.modelData.tone.b, 0.25)
                                                                 : keyItem.modelData.tone
                        border.width: keyItem.modelData.shape === "ring" ? 1 : 0
                        border.color: keyItem.modelData.tone
                    }
                    Txt {
                        text: keyItem.modelData.label
                        color: keyItem.on ? Constants.ink : Constants.inkMuted
                        font.pixelSize: 11
                    }
                }
            }
        }
    }
    Rectangle {
        id: explainCard
        visible: graph.explainKey !== "" && !graph.follow && !graph.compact
        x: 16
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 118
        width: Math.min(520, graph.width - 32)
        height: explainColumn.height + 28
        radius: Constants.radius
        color: Constants.tipGlass
        border.width: 1
        border.color: Constants.line
        Column {
            id: explainColumn
            x: 16; y: 14
            width: parent.width - 60
            spacing: 6
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                font.weight: Font.Bold
                font.pixelSize: Constants.sizeSmall
                text: graph.explainKey !== "" ? graph.explainText[graph.explainKey][0] : ""
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                color: Constants.inkMuted
                lineHeight: 1.5
                font.pixelSize: Constants.sizeSmall
                text: graph.explainKey !== "" ? graph.explainText[graph.explainKey][1] : ""
            }
        }
        AbstractButton {
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("關閉")
            anchors.right: parent.right
            anchors.rightMargin: 8
            y: 8
            width: 28; height: 28
            onClicked: graph.explainKey = ""
            background: Rectangle { radius: 4; color: parent.hovered ? Constants.hover : "transparent" }
            contentItem: Txt { text: "✕"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; muted: true }
        }
    }

    Txt {
        anchors.right: parent.right
        anchors.rightMargin: 16
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 14
        visible: Backend.neuroHidden > 0 && !graph.follow && !graph.compact
        color: Constants.inkFaint
        font.pixelSize: 11
        text: Constants.plural(qsTr("只畫出行數最多的 %1 個檔案,另外 %2 個沒有畫出來").arg(graph.info.length).arg(Backend.neuroHidden))
    }
    Txt {
        anchors.centerIn: parent
        visible: graph.info.length === 0
        color: Constants.inkFaint
        text: graph.scanning ? qsTr("正在找出專案裡的檔案…") : qsTr("沒有可以畫的檔案。")
    }
}
