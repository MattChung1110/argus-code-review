import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 功能地圖:查一個功能牽涉到哪些程式、資料表與資料流。兩種角度,共用上方的搜尋與右邊的 3D 關聯圖:
//   從畫面查:左邊是專案真正的介面(在另一個行程、專案的複本裡跑),可以直接操作;
//             滑鼠指到可以查的按鈕會出現框,按下去右邊就以那顆按鈕為中心。也可以看截圖或按鈕清單。
//   從程式查:用選的。模組依資料夾分組(展開看函式)、資料表、資料來源與去向。
//   右邊:3D 關聯圖,往外找 1 到 5 階,每一階有自己的環境顏色;線上有方向。點兩下節點換成以它為中心。
// 左右的寬度可以拖曳分隔線調整,左邊也可以收起讓圖佔滿。
Item {
    id: page

    readonly property int side: Constants.side
    readonly property var map: Backend.featureMap
    readonly property var view: Backend.featureGraph
    readonly property var live: Backend.liveUi
    property string angle: "ui"                     // ui(從畫面查)或 code(從程式查)
    property string look: "live"                    // 從畫面查:live(可以操作)、shot(截圖)、list(按鈕清單)
    property string liveStart: ""                   // 可以操作的介面從哪個畫面開始(空的 = 專案的主畫面)
    property string owner: ""                       // 截圖與按鈕清單在看哪個畫面
    property var items: []
    property string browseKind: "modules"           // 從程式查:modules、tables、data
    property string expanded: ""                    // 從程式查:展開的模組
    property var rows: []
    property bool leftOpen: true
    property real leftWidth: 0.5
    readonly property bool uiMode: angle === "ui" && map.hasUi
    // 和中心有關的節點(左邊的畫面與清單上用紫色標出來)
    readonly property var relatedIds: {
        var found = {}
        var nodes = view.nodes || []
        for (var i = 0; i < nodes.length; i++)
            found[nodes[i].id] = true
        return found
    }

    function openOwner(id) {
        owner = id
        items = Backend.featureItems(id)
        if (id.indexOf("screen:") === 0)
            Backend.showFeatureScreen(id)
    }
    function refreshRows() { rows = map.ready ? Backend.featureBrowse(browseKind, codeFilter.text, expanded) : [] }
    // 圖整理好了:沒有介面的專案直接用「從程式查」;有介面的先準備好第一個畫面
    function autoOpen() {
        if (!map.ready)
            return
        if (!map.hasUi)
            angle = "code"
        if (owner === "" && map.hasUi && map.screens.length > 0)
            openOwner(map.screens[0].id)
        refreshRows()
        ensureLive()
    }
    // 可以操作的介面:在這一頁、選了「從畫面查」的「操作」、而且還沒開的時候才開
    function startLive(value) {
        // 縮小的比例:以 1200 × 760 的介面放得進來為準(介面在這個大小下排版,再整個縮小,字一樣清楚)
        Backend.setLiveWidth(Math.round(Math.min(liveArea.width, liveArea.height * 1200 / 760)))
        liveStartedWidth = liveArea.width
        liveScreen = value
        Backend.startLiveUi(value)
    }
    property var code: null                         // 正在看的程式碼(Backend.featureCode 的結果);null 是沒有在看
    property string liveScreen: ""                  // 可以操作的介面現在在哪個畫面(畫面清單上標出來)
    // 放介面的地方變大或變小很多(例如按了「左邊放大」):重新開一次,縮小的比例才會對
    property real liveStartedWidth: 0
    Timer {
        id: liveResize
        interval: 700
        onTriggered: {
            if (page.live.state === "ready" && page.liveStartedWidth > 0
                    && Math.abs(liveArea.width - page.liveStartedWidth) / page.liveStartedWidth > 0.15)
                page.startLive(page.liveScreen)
        }
    }
    // 自動開只限已經信任的專案:沒信任時要等使用者按「執行這個專案的介面」(第 36 代:一打開這一頁就跳出
    // 「信任這個專案嗎?」,換到別頁對話框還留著)。信任的詢問仍然要問,只是一定是按了按鈕之後。
    function ensureLive() {
        if (page.visible && Backend.page === "features" && map.ready && uiMode && look === "live" && leftOpen
                && live.state === "off" && Backend.projectTrusted)
            page.startLive(liveStart)
    }
    // 圖變了之後下一輪再整理。用自己的 Timer 而不是 Qt.callLater:換頁時這一頁已經刪掉,Timer 會跟著刪掉,不會去叫已經不在的函式
    onMapChanged: autoOpenSoon.restart()
    Timer { id: autoOpenSoon; interval: 0; onTriggered: page.autoOpen() }
    onUiModeChanged: ensureLiveSoon.restart()
    onLookChanged: ensureLiveSoon.restart()
    onLeftOpenChanged: ensureLiveSoon.restart()
    onVisibleChanged: ensureLiveSoon.restart()
    onBrowseKindChanged: refreshRows()
    onExpandedChanged: refreshRows()
    // 中心換成別的畫面上的按鈕(例如從搜尋選的):截圖與清單跟著換到那個畫面
    readonly property string centreScreen: {
        var c = (view.nodes || [])[0]
        return c && (c.kind === "action" || c.kind === "screen") && c.path ? "screen:" + c.path : ""
    }
    onCentreScreenChanged: followCentreSoon.restart()
    Timer { id: ensureLiveSoon; interval: 0; onTriggered: page.ensureLive() }
    Timer { id: followCentreSoon; interval: 0; onTriggered: page.followCentre() }
    function followCentre() {
        if (centreScreen !== "" && centreScreen !== owner && map.hasUi)
            openOwner(centreScreen)
    }
    Component.onCompleted: autoOpen()
    Component.onDestruction: Backend.stopLiveUi()
    // 換了專案:左邊從頭來
    property string project: Backend.projectPath
    onProjectChanged: {
        Backend.stopLiveUi()
        owner = ""; items = []; expanded = ""; liveStart = ""; search.text = ""; codeFilter.text = ""; angle = "ui"
        autoOpen()
    }

    // ---- 搜尋 ----
    Field {
        id: search
        x: page.side
        y: 16
        width: Math.min(560, parent.width - page.side * 2 - 260)
        placeholderText: qsTr("搜尋:介面上的文字、畫面、模組、函式、資料表…")
        onTextChanged: results.model = text.trim().length >= 1 ? Backend.searchFeatures(text) : []
        Keys.onReturnPressed: if (results.count > 0) results.choose(0)
        Keys.onDownPressed: if (results.count > 0) { results.currentIndex = 0; results.itemAtIndex(0).forceActiveFocus(Qt.TabFocusReason) }
    }
    Txt {
        anchors.left: search.right
        anchors.leftMargin: 16
        anchors.verticalCenter: search.verticalCenter
        anchors.right: topButtons.left
        anchors.rightMargin: 12
        elide: Text.ElideRight
        muted: true
        font.pixelSize: Constants.sizeSmall
        text: !page.map.ready ? (page.map.reason !== "" ? page.map.reason
                                 : qsTr("正在整理程式之間的關係") + ((page.map.progress || -1) >= 0 ? " " + Math.round(page.map.progress * 100) + "%" : "…"))
            : Constants.plural(qsTr("共 %1 個項目").arg(page.map.total))
    }
    Row {
        id: topButtons
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.verticalCenter: search.verticalCenter
        spacing: 8
        ActionButton {
            glyph: Constants.icoSpread
            visible: page.leftOpen
            text: page.leftWidth > 0.55 ? qsTr("左邊恢復") : qsTr("左邊放大")
            onClicked: page.leftWidth = page.leftWidth > 0.55 ? 0.5 : 0.66
        }
        ActionButton {
            glyph: page.leftOpen ? Constants.icoPaneClose : Constants.icoPaneOpen
            text: page.leftOpen ? qsTr("收起左邊") : qsTr("顯示左邊")
            onClicked: page.leftOpen = !page.leftOpen
        }
    }

    // ---- 左邊:兩種查法 ----
    Rectangle {
        id: left
        visible: page.leftOpen
        x: page.side
        anchors.top: search.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: page.leftOpen ? Math.max(320, Math.min(parent.width * 0.7, parent.width * page.leftWidth)) : 0
        radius: Constants.cardRadius
        color: Constants.card
        clip: true

        Segmented {
            id: angleSwitch
            x: 14; y: 12
            segmentWidth: 96
            visible: page.map.hasUi
            options: [{ "key": "ui", "label": qsTr("從畫面查") }, { "key": "code", "label": qsTr("從程式查") }]
            value: page.uiMode ? "ui" : "code"
            onChosen: function (key) { page.angle = key }
        }
        Txt {
            id: codeHeading
            objectName: "codeHeading"
            x: 14
            anchors.verticalCenter: angleSwitch.verticalCenter
            visible: !page.map.hasUi
            font.weight: Font.Bold
            text: qsTr("從程式查")
        }
        Txt {
            objectName: "angleHint"
            // 沒有 QML 介面時接在「從程式查」後面(英文的標題比中文長,固定的位移會壓到標題)
            anchors.left: page.map.hasUi ? angleSwitch.right : codeHeading.right
            anchors.leftMargin: 12
            anchors.right: parent.right
            anchors.rightMargin: 14
            anchors.verticalCenter: angleSwitch.verticalCenter
            elide: Text.ElideRight
            muted: true
            font.pixelSize: Constants.sizeTiny
            text: !page.map.ready ? qsTr("整理好之後就可以查")
                : !page.map.hasUi ? qsTr("這個專案沒有 QML 介面:用選的查模組、函式、資料表與資料流")
                : page.uiMode ? qsTr("直接操作專案的介面,按下按鈕就查它的關聯")
                : qsTr("用選的:模組、函式、資料表、資料來源與去向")
        }

        // ================= 從畫面查 =================
        Item {
            id: uiPane
            visible: page.uiMode
            anchors.top: angleSwitch.bottom
            anchors.topMargin: 10
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.right: parent.right

            Segmented {
                id: lookSwitch
                x: 14
                segmentWidth: 64
                options: [{ "key": "live", "label": qsTr("操作") }, { "key": "shot", "label": qsTr("截圖") }, { "key": "list", "label": qsTr("清單") }]
                value: page.look
                onChosen: function (key) { page.look = key }
            }
            Picker {
                id: screenPicker
                anchors.left: lookSwitch.right
                anchors.leftMargin: 10
                anchors.right: restartButton.visible ? restartButton.left : parent.right
                anchors.rightMargin: 10
                anchors.verticalCenter: lookSwitch.verticalCenter
                readonly property bool forLive: page.look === "live"
                model: (forLive ? [{ "value": "", "text": qsTr("從專案的主畫面開始") }] : []).concat(page.map.screens.map(function (s) {
                    return { "value": s.id, "text": s.label + (s.sub ? "  ·  " + s.sub : "") + "(" + s.count + ")" }
                }))
                onActivated: function (index) {
                    var value = model[index].value
                    if (forLive) {
                        page.liveStart = value
                        page.startLive(value)
                    }
                    if (value !== "")
                        page.openOwner(value)
                }
                function sync() { pick(forLive ? page.liveStart : page.owner) }
                onForLiveChanged: Qt.callLater(sync)
                onModelChanged: Qt.callLater(sync)
                Connections {
                    target: page
                    function onOwnerChanged() { screenPicker.sync() }
                    function onLiveStartChanged() { screenPicker.sync() }
                }
            }
            ActionButton {
                id: restartButton
                visible: page.look === "live"
                anchors.right: parent.right
                anchors.rightMargin: 14
                anchors.verticalCenter: lookSwitch.verticalCenter
                glyph: Constants.icoPlay
                text: page.live.state === "off" ? qsTr("執行介面") : qsTr("重新開始")
                onClicked: page.startLive(page.liveStart)
            }

            // ---- 操作:左邊是畫面清單(小縮圖),點一下介面就換到那個畫面 ----
            ListView {
                id: screenList
                visible: page.look === "live"
                x: 10
                anchors.top: lookSwitch.bottom
                anchors.topMargin: 10
                anchors.bottom: liveNote.top
                anchors.bottomMargin: 6
                width: 132
                clip: true
                spacing: 6
                model: page.map.screens
                ScrollBar.vertical: ScrollBar {}
                delegate: AbstractButton {
                    id: thumb
                    required property var modelData
                    readonly property bool current: page.liveScreen === modelData.id
                    readonly property string image: Backend.thumbRev >= 0 && thumb.ListView.view.visible ? Backend.screenThumb(modelData.id) : ""
                    width: ListView.view.width - 10
                    height: 96
                    hoverEnabled: true
                    Accessible.role: Accessible.ListItem
                    Accessible.name: modelData.label
                    Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, thumb, null, -1) }
                    onClicked: {
                        page.liveScreen = modelData.id
                        page.openOwner(modelData.id)
                        if (page.live.state === "ready")
                            Backend.openLiveScreen(modelData.id)
                        else
                            page.startLive(modelData.id)
                    }
                    ToolTip.visible: hovered
                    ToolTip.delay: 400
                    ToolTip.text: modelData.label + (modelData.sub ? "\n" + modelData.sub : "") + Constants.plural(qsTr("\n%1 個可以查的按鈕").arg(modelData.count))
                    background: Rectangle {
                        radius: Constants.radius
                        color: thumb.current ? Constants.primarySoft : thumb.hovered ? Constants.hover : "transparent"
                        border.width: thumb.visualFocus ? 2 : thumb.current ? 1 : 0
                        border.color: thumb.visualFocus ? Constants.focus : Constants.primary
                    }
                    contentItem: Column {
                        spacing: 4
                        Rectangle {
                            width: thumb.width - 12
                            height: 66
                            x: 6
                            radius: 4
                            color: Constants.thumbBg
                            border.width: 1
                            border.color: Constants.line
                            clip: true
                            Image {
                                anchors.fill: parent
                                anchors.margins: 1
                                source: thumb.image
                                sourceSize.width: 240
                                fillMode: Image.PreserveAspectFit
                                asynchronous: true
                                smooth: true
                            }
                            Spinner {
                                visible: thumb.image === ""
                                anchors.centerIn: parent
                                width: 16; height: 16
                                thickness: 2
                            }
                        }
                        Txt {
                            x: 6
                            width: thumb.width - 12
                            elide: Text.ElideRight
                            text: thumb.modelData.label
                            font.pixelSize: Constants.sizeTiny
                            color: thumb.current ? Constants.primaryStrong : Constants.ink
                        }
                    }
                }
            }

            // ---- 操作:專案真正的介面(另一個行程),嵌在這裡 ----
            Rectangle {
                id: liveArea
                visible: page.look === "live"
                onWidthChanged: liveResize.restart()
                anchors.left: screenList.right
                anchors.leftMargin: 6
                anchors.top: lookSwitch.bottom
                anchors.topMargin: 10
                anchors.bottom: liveNote.top
                anchors.bottomMargin: 6
                anchors.right: parent.right
                anchors.rightMargin: 10
                radius: Constants.radius
                color: Constants.deepSpace
                border.width: 1
                border.color: page.live.state === "ready" ? Constants.alpha(Constants.cyanBright, 0.5) : Constants.line

                // Argus 自己的彈出視窗(對話框、搜尋結果)蓋到這裡時,先把嵌進來的介面藏起來,不然會擋住
                readonly property bool covered: {
                    if (results.parent.visible && search.activeFocus && results.count > 0)
                        return true
                    var overlay = Overlay.overlay
                    if (!overlay)
                        return false
                    var shown = overlay.visibleChildren
                    for (var i = 0; i < shown.length; i++)
                        if (shown[i].width * shown[i].height > 240 * 160)
                            return true
                    return false
                }
                WindowContainer {
                    id: liveContainer
                    anchors.fill: parent
                    anchors.margins: 1
                    // 只有真的在這一頁、看得到的時候才顯示:原生的視窗不管透明度,顯示出來就會蓋在別的頁面上
                    // (離開功能地圖時,後端也會直接把介面的行程關掉)
                    readonly property bool showing: page.live.state === "ready" && Backend.liveWindow !== null && page.visible
                                                    && page.opacity > 0.5 && Backend.page === "features" && !liveArea.covered
                                                    && page.leftOpen && page.uiMode && page.look === "live"
                    window: Backend.liveWindow
                    visible: showing
                }
                LoadingVeil {
                    busy: page.live.state === "starting"
                    expected: 4
                    text: qsTr("正在啟動專案的介面(在專案的複本、另一個行程裡,約 3 到 5 秒)…")
                }
                Column {
                    anchors.centerIn: parent
                    width: parent.width - 48
                    spacing: 12
                    visible: page.live.state === "failed" || page.live.state === "off"
                    Txt {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                        muted: true
                        lineHeight: 1.4
                        text: page.live.state === "failed" ? page.live.reason
                            : qsTr("這裡可以直接操作專案自己的介面。它會在另一個行程、專案的複本裡執行專案的程式(用預覽資料),按下按鈕才會啟動。")
                    }
                    Row {
                        anchors.horizontalCenter: parent.horizontalCenter
                        spacing: 10
                        ActionButton {
                            visible: page.live.state === "off"
                            glyph: Constants.icoPlay
                            text: qsTr("執行這個專案的介面")
                            onClicked: page.startLive(page.liveStart)
                        }
                        ActionButton { visible: page.live.state === "failed"; glyph: Constants.icoReset; text: qsTr("重新開始"); onClicked: page.startLive(page.liveStart) }
                        ActionButton { glyph: Constants.icoPicture; text: qsTr("改看截圖"); onClicked: page.look = "shot" }
                    }
                }
            }
            Txt {
                id: liveNote
                x: 14
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 10
                width: parent.width - 28
                visible: liveArea.visible
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: qsTr("滑鼠指到可以查的按鈕會出現青色框,按下去右邊就查它的關聯(按鈕也會照常動作:切分頁、打開視窗);黃色框是目前的中心。畫面太小時按上方的「左邊放大」。用的是預覽資料,不接真的後端。")
            }

            // ---- 真正的畫面 ----
            Rectangle {
                id: shotArea
                readonly property var shot: Backend.featureShot
                visible: page.look === "shot"
                x: 10
                anchors.top: lookSwitch.bottom
                anchors.topMargin: 10
                anchors.bottom: shotNote.top
                anchors.bottomMargin: 6
                width: parent.width - 20
                radius: Constants.radius
                color: Constants.deepSpace
                border.width: 1
                border.color: Constants.line

                // 可以放大:滾輪以游標為中心放大縮小,放大後拖曳移動
                Item {
                    id: viewport
                    anchors.fill: parent
                    anchors.margins: 6
                    clip: true
                    property real zoom: 1
                    function fit() { zoom = 1; canvas.x = 0; canvas.y = 0 }
                    function clampPan() {
                        canvas.x = Math.min(0, Math.max(width - width * zoom, canvas.x))
                        canvas.y = Math.min(0, Math.max(height - height * zoom, canvas.y))
                    }
                    Connections {
                        target: shotArea
                        function onShotChanged() { if (shotArea.shot.screen !== viewport.lastScreen) { viewport.lastScreen = shotArea.shot.screen; viewport.fit() } }
                    }
                    property string lastScreen: ""
                    WheelHandler {
                        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                        onWheel: function (event) {
                            var z2 = Math.max(1, Math.min(6, viewport.zoom * (event.angleDelta.y > 0 ? 1.18 : 1 / 1.18)))
                            var cx = (point.position.x - canvas.x) / viewport.zoom, cy = (point.position.y - canvas.y) / viewport.zoom
                            viewport.zoom = z2
                            canvas.x = point.position.x - cx * z2
                            canvas.y = point.position.y - cy * z2
                            viewport.clampPan()
                        }
                    }
                    DragHandler {
                        target: canvas
                        enabled: viewport.zoom > 1.01
                        xAxis.minimum: viewport.width - viewport.width * viewport.zoom
                        xAxis.maximum: 0
                        yAxis.minimum: viewport.height - viewport.height * viewport.zoom
                        yAxis.maximum: 0
                    }
                    Item {
                        id: canvas
                        width: viewport.width
                        height: viewport.height
                        transformOrigin: Item.TopLeft
                        scale: viewport.zoom
                Image {
                    id: shotImage
                    anchors.fill: parent
                    source: shotArea.shot.image || ""
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    smooth: true
                    mipmap: true
                    opacity: status === Image.Ready ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
                }
                // 按鈕的位置:對齊圖實際畫出來的範圍
                Item {
                    id: spots
                    x: (shotImage.width - shotImage.paintedWidth) / 2
                    y: (shotImage.height - shotImage.paintedHeight) / 2
                    width: shotImage.paintedWidth
                    height: shotImage.paintedHeight
                    visible: shotImage.status === Image.Ready
                    Repeater {
                        model: shotArea.shot.hotspots || []
                        delegate: Rectangle {
                            id: spot
                            required property var modelData
                            readonly property bool chosen: page.view.centre === modelData.id
                            readonly property bool near: page.relatedIds[modelData.id] === true && !chosen
                            x: modelData.x * spots.width - 2
                            y: modelData.y * spots.height - 2
                            width: Math.max(10, modelData.w * spots.width + 4)
                            height: Math.max(10, modelData.h * spots.height + 4)
                            radius: 5
                            color: chosen ? Constants.alpha(Constants.primary, 0.22) : spotHover.hovered ? Constants.alpha(Constants.primary, 0.14)
                                 : near ? Constants.alpha(Constants.violet, 0.14) : "transparent"
                            border.width: chosen || activeFocus ? 2 : spotHover.hovered ? 1.5 : 1
                            border.color: activeFocus ? Constants.focus : chosen || spotHover.hovered ? Constants.primary : near ? Constants.violet : Constants.alpha(Constants.primary, 0.45)
                            activeFocusOnTab: true
                            Accessible.role: Accessible.Button
                            Accessible.name: modelData.label
                            Keys.onPressed: function (event) { event.accepted = Constants.pointKeys(event, spot, function () { Backend.selectFeature(spot.modelData.id) }) }
                            Behavior on color { ColorAnimation { duration: 160 } }
                            // 選到的按鈕外面有一圈慢慢擴散的光
                            Rectangle {
                                visible: spot.chosen
                                anchors.centerIn: parent
                                width: parent.width + 10 * ripple.t
                                height: parent.height + 10 * ripple.t
                                radius: parent.radius + 4
                                color: "transparent"
                                border.width: 1.5
                                border.color: Constants.primary
                                opacity: 0.8 * (1 - ripple.t)
                                QtObject {
                                    id: ripple
                                    property real t: 0
                                    NumberAnimation on t { running: spot.chosen && !Backend.reduceMotion; from: 0; to: 1; duration: 1400; loops: Animation.Infinite }
                                }
                            }
                            HoverHandler { id: spotHover; cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: Backend.selectFeature(spot.modelData.id) }
                            ToolTip.visible: spotHover.hovered
                            ToolTip.delay: 250
                            ToolTip.text: spot.modelData.label
                        }
                    }
                }
                    }
                }
                ActionButton {
                    glyph: Constants.icoFit
                    visible: viewport.zoom > 1.01
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 12
                    text: qsTr("符合大小")
                    onClicked: viewport.fit()
                }
                LoadingVeil {
                    busy: shotArea.shot.busy === true || (shotImage.status === Image.Loading)
                    expected: 4
                    text: qsTr("正在把這個畫面畫出來(在專案的複本裡,第一次約 3 到 5 秒)…")
                }
                Txt {
                    anchors.centerIn: parent
                    width: parent.width - 48
                    visible: !shotArea.shot.busy && !shotArea.shot.ready
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.4
                    text: (shotArea.shot.reason || qsTr("選一個畫面。")) + (shotArea.shot.reason ? qsTr("\n可以切到「按鈕清單」看這個畫面上的按鈕。") : "")
                }
            }
            Txt {
                id: shotNote
                x: 14
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 10
                width: parent.width - 28
                visible: shotArea.visible
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: !shotArea.shot.ready ? ""
                    : qsTr("框起來的按鈕可以點,紫色框和中心有關。滾輪放大、拖曳移動。")
                      + ((shotArea.shot.hidden || 0) > 0 ? qsTr("另外 %1 個要切分頁、捲動或先打開才看得到,在「按鈕清單」裡。").arg(shotArea.shot.hidden) : "")
            }

            // ---- 清單:選到的畫面上的按鈕 ----
            Item {
                id: listArea
                visible: page.look === "list"
                x: 14
                anchors.top: lookSwitch.bottom
                anchors.topMargin: 12
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 12
                width: parent.width - 28
                Txt {
                    id: itemsTitle
                    width: parent.width - 120
                    elide: Text.ElideRight
                    font.weight: Font.Bold
                    font.pixelSize: Constants.sizeSmall
                    text: page.owner === "" ? qsTr("先在上面選一個畫面") : qsTr("畫面上的按鈕與選項(%1)").arg(page.items.length)
                }
                AbstractButton {
                    Accessible.role: Accessible.Button
                    Accessible.name: qsTr("看整個畫面的關聯")
                    id: wholeOwner
                    visible: page.owner !== ""
                    anchors.right: parent.right
                    anchors.verticalCenter: itemsTitle.verticalCenter
                    hoverEnabled: true
                    onClicked: Backend.selectFeature(page.owner)
                    Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, wholeOwner, null, -1) }
                    contentItem: Txt {
                        text: qsTr("看整個畫面的關聯")
                        color: wholeOwner.hovered ? Constants.primaryStrong : Constants.primary
                        font.pixelSize: Constants.sizeTiny
                    }
                    background: Rectangle { color: "transparent"; radius: 3
                                            border.width: wholeOwner.visualFocus ? 2 : 0; border.color: Constants.focus }
                }
                Flickable {
                    anchors.top: itemsTitle.bottom
                    anchors.topMargin: 10
                    anchors.bottom: parent.bottom
                    width: parent.width
                    clip: true
                    contentHeight: chips.height
                    ScrollBar.vertical: ScrollBar {}
                    Flow {
                        id: chips
                        width: parent.width - 8
                        spacing: 8
                        Repeater {
                            model: page.items
                            delegate: AbstractButton {
                                id: chip
                                required property var modelData
                                readonly property bool chosen: page.view.centre === modelData.id
                                height: 32
                                leftPadding: 12; rightPadding: 12
                                hoverEnabled: true
                                ToolTip.visible: hovered
                                ToolTip.delay: 400
                                ToolTip.text: modelData.label + (modelData.sub ? "\n" + modelData.sub : "") + "\n" + modelData.path
                                              + (modelData.line ? ":" + modelData.line : "")
                                onClicked: Backend.selectFeature(modelData.id)
                                Accessible.role: Accessible.Button
                                Accessible.name: modelData.label
                                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, chip, null, -1) }
                                background: Rectangle {
                                    radius: 16
                                    color: chip.chosen ? Constants.primarySoft : chip.hovered ? Constants.hover : Constants.raised
                                    border.width: chip.visualFocus ? 2 : chip.chosen || page.relatedIds[chip.modelData.id] === true ? 1 : 0
                                    border.color: chip.visualFocus ? Constants.focus : chip.chosen ? Constants.primary : Constants.violet
                                }
                                contentItem: Txt {
                                    text: chip.modelData.label
                                    font.pixelSize: Constants.sizeSmall
                                    color: chip.chosen ? Constants.primaryStrong : Constants.ink
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                    }
                }
            }
        }

        // ================= 從程式查 =================
        Item {
            id: codePane
            visible: !page.uiMode
            anchors.top: angleSwitch.bottom
            anchors.topMargin: 10
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.right: parent.right

            Segmented {
                id: kindSwitch
                x: 14
                segmentWidth: 92
                options: [{ "key": "modules", "label": qsTr("模組與函式") }, { "key": "tables", "label": qsTr("資料表") },
                          { "key": "data", "label": qsTr("資料來源") }]
                value: page.browseKind
                onChosen: function (key) { page.browseKind = key }
            }
            Field {
                id: codeFilter
                anchors.left: kindSwitch.right
                anchors.leftMargin: 10
                anchors.right: parent.right
                anchors.rightMargin: 14
                anchors.verticalCenter: kindSwitch.verticalCenter
                placeholderText: page.browseKind === "modules" ? qsTr("篩選:資料夾、檔案、函式名稱…") : qsTr("篩選名稱…")
                onTextChanged: filterDelay.restart()
                Timer { id: filterDelay; interval: 220; onTriggered: page.refreshRows() }
            }
            ListView {
                id: browser
                x: 8
                anchors.top: kindSwitch.bottom
                anchors.topMargin: 10
                anchors.bottom: browseNote.top
                anchors.bottomMargin: 6
                width: parent.width - 16
                clip: true
                model: page.rows
                reuseItems: true
                ScrollBar.vertical: ScrollBar {}
                section.property: page.browseKind === "modules" ? "folder" : ""
                section.criteria: ViewSection.FullString
                section.delegate: Item {
                    required property string section
                    width: ListView.view.width - 8
                    height: 30
                    Txt {
                        x: 8
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 6
                        width: parent.width - 16
                        elide: Text.ElideMiddle
                        text: section
                        font.pixelSize: Constants.sizeTiny
                        font.weight: Font.Bold
                        color: Constants.inkFaint
                    }
                }
                delegate: AbstractButton {
                    Accessible.role: Accessible.ListItem
                    Accessible.name: row.modelData.label
                    id: row
                    required property var modelData
                    readonly property bool chosen: page.view.centre === modelData.id
                    readonly property bool near: page.relatedIds[modelData.id] === true && !chosen
                    width: ListView.view.width - 8
                    height: modelData.depth === 2 ? 30 : 40
                    hoverEnabled: true
                    onClicked: {
                        if (modelData.kind === "module")
                            page.expanded = page.expanded === modelData.id ? "" : modelData.id
                        Backend.selectFeature(modelData.id)
                    }
                    Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, row, null, -1) }
                    background: Rectangle {
                        radius: Constants.radius
                        color: row.chosen ? Constants.primarySoft : row.hovered ? Constants.hover : "transparent"
                        border.width: row.visualFocus ? 2 : 0
                        border.color: Constants.focus
                    }
                    contentItem: Item {
                        Icon {
                            id: chevron
                            visible: row.modelData.kind === "module"
                            x: 6
                            anchors.verticalCenter: parent.verticalCenter
                            glyph: row.modelData.open ? Constants.icoChevronDown : Constants.icoNext
                            size: 12
                            color: Constants.inkMuted
                        }
                        Rectangle {
                            id: dot
                            x: row.modelData.depth === 2 ? 30 : 24
                            anchors.verticalCenter: parent.verticalCenter
                            width: 7; height: 7
                            radius: row.modelData.kind === "table" ? 1 : 4
                            color: graph3d.colors[row.modelData.kind] || Constants.blue
                            border.width: row.near ? 2 : 0
                            border.color: Constants.violet
                        }
                        Txt {
                            id: rowLabel
                            anchors.left: dot.right
                            anchors.leftMargin: 8
                            y: row.modelData.depth === 2 ? (parent.height - height) / 2 : 3
                            width: parent.width - x - 60
                            elide: Text.ElideRight
                            text: row.modelData.label
                            font.pixelSize: Constants.sizeSmall
                            font.weight: row.modelData.depth === 1 ? Font.Bold : Font.Normal
                            color: row.chosen ? Constants.primaryStrong : Constants.ink
                        }
                        Txt {
                            visible: row.modelData.depth === 1
                            anchors.left: rowLabel.left
                            y: 21
                            width: rowLabel.width
                            elide: Text.ElideRight
                            text: row.modelData.kind === "table" || row.modelData.kind === "data"
                                  ? qsTr("寫入或送出的 %1 個、讀取或接收的 %2 個").arg(row.modelData.writers || 0).arg(row.modelData.readers || 0)
                                  : row.modelData.sub
                            muted: true
                            font.pixelSize: Constants.sizeTiny
                        }
                        Txt {
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            visible: row.modelData.depth === 2 ? false : true
                            text: row.modelData.kind === "module" ? Constants.plural(qsTr("%1 個函式").arg(row.modelData.count)) : row.modelData.count
                            muted: true
                            font.pixelSize: Constants.sizeTiny
                        }
                    }
                }
            }
            Txt {
                id: browseNote
                x: 14
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 10
                width: parent.width - 28
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: !page.map.ready ? "" : page.rows.length === 0 ? qsTr("沒有符合的項目。")
                    : page.browseKind === "modules" ? qsTr("點模組展開函式,同時查整個模組的關聯;點函式查它的關聯。")
                      + (page.rows.length >= 1500 ? qsTr("清單只列前 1,500 項,用篩選縮小範圍。") : "")
                    : page.browseKind === "tables" ? qsTr("點資料表,查哪些函式寫入或讀取它,再往外找是哪些按鈕觸發的。")
                    : qsTr("點資料的來源或去向(檔案、網路、資料庫、使用者輸入…),查哪些函式接收或送出。")
            }
        }
    }

    // 拖曳分隔線調整左右的寬度
    Rectangle {
        id: splitter
        visible: page.leftOpen
        x: left.x + left.width + 4
        anchors.top: left.top
        anchors.bottom: left.bottom
        width: 6
        radius: 3
        color: splitDrag.active || splitHover.hovered ? Constants.line : "transparent"
        HoverHandler { id: splitHover; cursorShape: Qt.SplitHCursor }
        DragHandler {
            id: splitDrag
            target: null
            xAxis.enabled: true
            yAxis.enabled: false
            property real start: 0
            onActiveChanged: if (active) start = page.leftWidth
            onTranslationChanged: page.leftWidth = Math.max(0.22, Math.min(0.7, start + translation.x / page.width))
        }
    }

    // ---- 右邊:3D 關聯圖 ----
    Rectangle {
        id: right
        anchors.left: page.leftOpen ? splitter.right : parent.left
        anchors.leftMargin: page.leftOpen ? 4 : page.side
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: search.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        radius: Constants.cardRadius
        color: Constants.space
        clip: true

        RelationGraph3D {
            id: graph3d
            anchors.fill: parent
            graph: page.view
            visible: page.view.nodes.length > 0
            onRecentre: function (id) { Backend.selectFeature(id) }
        }

        // 中心與階數
        Column {
            x: 16; y: 14
            width: parent.width - depthRow.width - 48
            spacing: 6
            visible: page.view.centre !== ""
            Txt {
                width: parent.width
                elide: Text.ElideRight
                text: page.view.label || ""
                font.pixelSize: Constants.sizeTitle
                font.weight: Font.Bold
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: Constants.plural(qsTr("%1 個相關的項目,%2 條關係").arg(Math.max(0, page.view.nodes.length - 1)).arg(page.view.edges.length))
                      + ((page.view.hidden || 0) > 0 ? qsTr(";太多了,另外 %1 個沒有畫出來").arg(page.view.hidden) : "")
            }
        }
        Row {
            id: depthRow
            anchors.right: parent.right
            anchors.rightMargin: 14
            y: 12
            spacing: 8
            visible: page.view.centre !== ""
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("往外找")
                muted: true
                font.pixelSize: Constants.sizeSmall
            }
            Column {
                spacing: 4
                Segmented {
                    id: depthSwitch
                    segmentWidth: 54
                    options: [{ "key": "1", "label": qsTr("1 階") }, { "key": "2", "label": qsTr("2 階") }, { "key": "3", "label": qsTr("3 階") },
                              { "key": "4", "label": qsTr("4 階") }, { "key": "5", "label": qsTr("5 階") }]
                    value: String(page.view.depth || 2)
                    onChosen: function (key) { Backend.setFeatureDepth(Number(key)) }
                }
                // 每一階的環境顏色(和圖上的球殼、軌道同色)
                Row {
                    x: (depthSwitch.width - 5 * depthSwitch.segmentWidth) / 2
                    Repeater {
                        model: 5
                        delegate: Item {
                            required property int index
                            width: depthSwitch.segmentWidth
                            height: 4
                            Rectangle {
                                anchors.centerIn: parent
                                width: 28; height: 3; radius: 2
                                color: graph3d.hopColor(index + 1)
                                opacity: index + 1 <= (page.view.depth || 2) ? 1 : 0.25
                            }
                        }
                    }
                }
            }
        }

        // 圖例
        Flow {
            x: 16
            width: parent.width - 32
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 12
            spacing: 14
            visible: page.view.centre !== ""
            Repeater {
                model: [{ "k": "screen", "t": qsTr("畫面") }, { "k": "action", "t": qsTr("按鈕與選項") }, { "k": "function", "t": qsTr("函式") },
                        { "k": "module", "t": qsTr("模組") }, { "k": "table", "t": qsTr("資料表") }, { "k": "data", "t": qsTr("資料來源與去向") }]
                delegate: Row {
                    required property var modelData
                    spacing: 5
                    Rectangle { width: 9; height: 9; radius: modelData.k === "table" ? 1 : 5; color: graph3d.colors[modelData.k]; anchors.verticalCenter: parent.verticalCenter }
                    Txt { text: modelData.t; muted: true; font.pixelSize: Constants.sizeTiny }
                }
            }
            Txt {
                text: qsTr("線的顏色是出發那一端的種類,越靠近目標越亮;光點與箭頭從來源流向目標;點兩下節點就以它為中心")
                muted: true
                font.pixelSize: Constants.sizeTiny
            }
        }

        // 點到的節點:說明
        Rectangle {
            readonly property var n: graph3d.pickedIndex >= 0 ? page.view.nodes[graph3d.pickedIndex] : null
            visible: n !== null && n !== undefined
            anchors.right: parent.right
            anchors.rightMargin: 14
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 58
            width: Math.min(360, parent.width * 0.4)
            height: info.implicitHeight + 24
            radius: Constants.radius
            color: Constants.alpha(Constants.panelInk, 0.94)
            border.width: 1
            border.color: Constants.line
            Column {
                id: info
                x: 12; y: 12
                width: parent.width - 24
                spacing: 6
                Txt { width: parent.width; wrapMode: Text.WrapAnywhere; font.weight: Font.Bold; text: parent.parent.n ? parent.parent.n.label : "" }
                Txt {
                    width: parent.width; wrapMode: Text.WrapAnywhere; muted: true; font.pixelSize: Constants.sizeTiny
                    text: parent.parent.n ? parent.parent.n.kindLabel + qsTr(",第 %1 階").arg(parent.parent.n.hop)
                                            + (parent.parent.n.path ? "\n" + parent.parent.n.path + (parent.parent.n.line ? ":" + parent.parent.n.line : "") : "") : ""
                }
                Flow {
                    id: infoButtons
                    width: parent.width
                    spacing: 8
                    readonly property var n: parent.parent.n
                    ActionButton {
                        glyph: Constants.icoCenter
                        text: qsTr("以它為中心")
                        onClicked: Backend.selectFeature(infoButtons.n.id)
                    }
                    ActionButton {
                        visible: infoButtons.n && infoButtons.n.path !== ""
                        glyph: Constants.icoCode
                        primary: true
                        text: qsTr("看程式碼")
                        onClicked: page.code = Backend.featureCode(infoButtons.n.id)
                    }
                    ActionButton {
                        visible: infoButtons.n && infoButtons.n.path !== ""
                        glyph: Constants.icoOpen
                        text: qsTr("看這個檔案的問題")
                        onClicked: Backend.showFile(infoButtons.n.path)
                    }
                }
            }
        }

        // 程式碼(只讀):蓋在圖上,關掉就回到圖
        Rectangle {
            id: codePanel
            visible: page.code !== null
            anchors.fill: parent
            anchors.margins: 10
            z: 30
            radius: Constants.radius
            color: Constants.alpha(Constants.panelInkDeep, 0.97)
            border.width: 1
            border.color: Constants.line
            readonly property var c: page.code || ({ "lines": [] })
            Txt {
                id: codeTitle
                x: 16; y: 14
                width: parent.width - codeButtons.width - 48
                elide: Text.ElideRight
                text: codePanel.c.title || ""
                font.pixelSize: Constants.sizeLead
                font.weight: Font.Bold
            }
            Txt {
                id: codePath
                x: 16
                anchors.top: codeTitle.bottom
                anchors.topMargin: 4
                width: codeTitle.width
                elide: Text.ElideMiddle
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: (codePanel.c.path || "") + (codePanel.c.focus ? qsTr("  第 %1 行").arg(codePanel.c.focus) : "")
                      + ((codePanel.c.more || 0) > 0 ? Constants.plural(qsTr("  (後面還有 %1 行沒有顯示)").arg(codePanel.c.more)) : "")
            }
            Row {
                id: codeButtons
                anchors.right: parent.right
                anchors.rightMargin: 14
                y: 14
                spacing: 8
                ActionButton {
                    visible: codePanel.c.ok === true
                    glyph: Constants.icoCopy
                    text: qsTr("複製")
                    onClicked: Backend.copyText(codePanel.c.lines.map(function (l) { return l.t }).join("\n"))
                }
                ActionButton {
                    visible: codePanel.c.ok === true
                    glyph: Constants.icoOpen
                    text: qsTr("用編輯器打開")
                    onClicked: Backend.openInEditor(codePanel.c.path)
                }
                ActionButton {
                    glyph: Constants.icoCancel
                    text: qsTr("關閉")
                    onClicked: page.code = null
                }
            }
            Txt {
                visible: codePanel.c.ok !== true
                anchors.centerIn: parent
                width: parent.width - 60
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                muted: true
                text: codePanel.c.reason || ""
            }
            ListView {
                id: codeLines
                visible: codePanel.c.ok === true
                x: 10
                anchors.top: codePath.bottom
                anchors.topMargin: 12
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 10
                width: parent.width - 20
                clip: true
                model: codePanel.c.lines
                ScrollBar.vertical: ScrollBar {}
                ScrollBar.horizontal: ScrollBar {}
                contentWidth: Math.max(width, 1400)
                flickableDirection: Flickable.AutoFlickDirection
                delegate: Rectangle {
                    required property var modelData
                    width: codeLines.contentWidth
                    height: 20
                    color: modelData.n === codePanel.c.focus ? Constants.alpha(Constants.cyanBright, 0.14) : "transparent"
                    Text {
                        textFormat: Text.PlainText
                        x: 4
                        width: 52
                        horizontalAlignment: Text.AlignRight
                        anchors.verticalCenter: parent.verticalCenter
                        text: parent.modelData.n
                        color: Constants.inkFaint
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeSmall
                    }
                    Text {
                        x: 68
                        anchors.verticalCenter: parent.verticalCenter
                        text: parent.modelData.t
                        textFormat: Text.PlainText
                        color: Constants.codeInk
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeSmall
                    }
                }
            }
        }

        // 還沒選
        Txt {
            anchors.centerIn: parent
            visible: page.view.centre === "" && page.map.busy !== true
            width: parent.width - 80
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            muted: true
            lineHeight: 1.5
            text: page.map.ready ? qsTr("從左邊選一個畫面上的按鈕,或在上方搜尋。\n這裡會以它為中心,畫出它呼叫的函式、讀寫的資料表、資料流,以及其他相關的模組。")
                                 : page.map.reason !== "" ? page.map.reason : qsTr("正在整理程式之間的關係…")
        }
        LoadingVeil {
            busy: page.map.busy === true
            progress: page.map.progress === undefined ? -1 : page.map.progress
            detail: page.map.step || ""
            text: qsTr("正在整理程式之間的關係…")
        }
    }

    // 搜尋結果:蓋在畫面上方
    Rectangle {
        visible: results.count > 0 && search.activeFocus
        x: search.x
        y: search.y + search.height + 4
        z: 50
        width: search.width
        height: Math.min(360, results.contentHeight + 12)
        radius: Constants.radius
        color: Constants.raised
        border.width: 1
        border.color: Constants.line
        ListView {
            id: results
            anchors.fill: parent
            anchors.margins: 6
            clip: true
            model: []
            function choose(i) {
                Backend.selectFeature(model[i].id)
                search.focus = false
            }
            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: hit.modelData.label
                id: hit
                required property var modelData
                required property int index
                width: ListView.view.width
                height: 38
                hoverEnabled: true
                onClicked: results.choose(index)
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, hit, results, hit.index) }
                background: Rectangle { radius: Constants.radius - 2; color: hit.hovered ? Constants.hover : "transparent"
                                        border.width: hit.visualFocus ? 2 : 0; border.color: Constants.focus }
                contentItem: Item {
                    Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: graph3d.colors[hit.modelData.kind] || Constants.primary }
                    Txt { x: 24; y: 3; width: parent.width - 120; elide: Text.ElideRight; text: hit.modelData.label; font.pixelSize: Constants.sizeSmall }
                    Txt { x: 24; y: 20; width: parent.width - 120; elide: Text.ElideRight; text: hit.modelData.match ? qsTr("畫面上有「%1」").arg(hit.modelData.match) : hit.modelData.path + (hit.modelData.line > 1 ? "  第 " + hit.modelData.line + " 行" : ""); muted: true; font.pixelSize: Constants.sizeTiny }
                    Txt { anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; text: Constants.tx(hit.modelData.kindLabel); muted: true; font.pixelSize: Constants.sizeTiny }
                }
            }
        }
    }
}
