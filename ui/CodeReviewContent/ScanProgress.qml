import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import CodeReview
import CodeReviewBackend

// 檢測中(以及檢測完回頭看過程)。整個畫面是一個 3D 場景:節點一個一個亮起來、連線一條一條長出來。
// 其他東西都浮在場景上面,不另外佔版面:
//   上方一條:這次是哪一種檢測(標籤)、進度、八個步驟。說明文字收在 i 裡,滑鼠移過去才顯示。
//   右上小視窗:正在處理的檔案(鏡頭跟著它)。
//   右下:檢測過程。平常只顯示最新一行,按一下展開看全部。
//   左下:圖例,按「圖例」才展開。
Item {
    id: page
    property bool followTrack: false     // 大圖的鏡頭跟著正在檢查的檔案(「跟著檢測」)
    // 立體網狀圖看到這一頁才建立。藏起來的那一刻不能刪(檢測完成、畫面切換的同一刻刪掉,Qt 會崩潰),
    // 等藏起來 5 秒、畫面已經不再畫它之後才刪,把記憶體還回來;這中間又看到這一頁就不刪
    property bool graphsMade: false
    onVisibleChanged: {
        if (visible) {
            releaseGraphs.stop()
            graphsMade = true
        } else if (graphsMade) {
            releaseGraphs.restart()
        }
    }
    Component.onCompleted: if (visible) graphsMade = true
    Timer {
        id: releaseGraphs
        interval: 5000
        onTriggered: if (!page.visible) page.graphsMade = false
    }

    readonly property int side: Constants.side
    readonly property var stages: Backend.stageStates
    readonly property bool scanning: Backend.state === "scanning"
    readonly property var purpose: Backend.scanPurpose
    // 檢測中:已經跑了幾秒(R3-2)。每秒向 Backend 問一次 scanClock.seconds(Backend 用開始檢測的時間算,
    // 不會因為畫面卡住或切換頁面而跑掉);一個步驟很久沒有進度時,數字照樣在走,看得出程式沒有停。
    property int elapsedSeconds: 0
    Timer {
        interval: 1000
        repeat: true
        triggeredOnStart: true
        running: page.scanning && page.visible
        onTriggered: page.elapsedSeconds = Backend.scanClock.seconds || 0
    }
    function clockText(seconds) {
        var s = Math.max(0, Math.floor(seconds))
        var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), r = s % 60
        return (h > 0 ? h + ":" + (m < 10 ? "0" : "") + m : m) + ":" + (r < 10 ? "0" : "") + r
    }
    readonly property int runningIndex: {
        for (var i = 0; i < stages.length; i++)
            if (stages[i].state === "running")
                return i
        return -1
    }
    property int hoveredStage: -1
    property bool logOpen: false
    property bool miniOpen: true
    // 兩張圖:整張圖與「正在處理」。平常整張圖在中間、正在處理在右上的小視窗;按交換鍵對調。
    // mix 是 0 到 1 的一個值,兩張圖的位置與大小都跟著它,所以是「互相換位置」的一個連續動作
    property bool wantSwap: false
    readonly property bool swapped: wantSwap && scanning
    readonly property bool miniShown: scanning && miniOpen
    property real mix: swapped ? 1 : 0
    Behavior on mix {
        NumberAnimation { duration: Backend.reduceMotion ? 0 : 560
                          easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve }
    }
    property real miniK: miniShown ? 1 : 0             // 小視窗收起與叫回來
    Behavior on miniK {
        NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick
                          easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve }
    }

    // ---- 場景 ----
    Rectangle {
        id: scene
        anchors.fill: parent
        anchors.leftMargin: page.side
        anchors.rightMargin: page.side
        anchors.topMargin: 14
        anchors.bottomMargin: page.side
        radius: Constants.cardRadius
        color: Constants.space
        clip: true

        // 小視窗的位置(右上)。兩張圖都往這裡縮、從這裡放大
        Item {
            id: slot
            anchors.right: parent.right
            anchors.rightMargin: 24
            anchors.top: bar.bottom
            anchors.topMargin: 22
            width: Math.min(340, Math.round(parent.width * 0.26))
            height: Math.round(width * 0.68)
        }

        // 兩張圖與光暈放在同一層,上面的標題列、小視窗外框與檢測過程都疊在這一層之上
        Item {
            id: stage
            anchors.fill: parent
            // 整張圖。k = 0 佔滿,k = 1 在小視窗
            Item {
                id: overMask
                x: overHolder.x; y: overHolder.y; width: overHolder.width; height: overHolder.height
                layer.enabled: true
                visible: false
                Rectangle { anchors.fill: parent; radius: Constants.radius + 4 }
            }
            Item {
                id: overHolder
                readonly property real k: page.mix
                x: slot.x * k
                y: slot.y * k
                width: scene.width + (slot.width - scene.width) * k
                height: scene.height + (slot.height - scene.height) * k
                z: page.swapped ? 2 : 1                    // 要縮到小視窗的那一張在上面,另一張在它後面放大
                opacity: 1 - k * (1 - page.miniK)
                scale: 1 - 0.08 * k * (1 - page.miniK)
                transformOrigin: Item.TopRight
                visible: opacity > 0.01
                clip: k > 0
                // 縮小時把四個角裁成圓角(圖本身是方的),才不會從外框的圓角露出來
                layer.enabled: k > 0
                layer.effect: MultiEffect { maskEnabled: true; maskSource: overMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0 }
                Rectangle { anchors.fill: parent; radius: Constants.radius + 4; color: Constants.panelDeep; opacity: overHolder.k }
                // 沒在檢測(這一頁看不到)時不建立網狀圖:開大專案時它們也會跟著重建,白白多停半秒以上
                Loader {
                    anchors.fill: parent
                    // 第一次看到這一頁才建立,建立之後就留著:檢測完成、這一頁被藏起來的那一刻刪掉立體圖,
                    // Qt 會去取已經不存在的視窗的縮放比例而崩潰(從檢測台開始檢測必定發生;第 10 輪引入,2026-11-30 修正)
                    active: page.graphsMade
                    sourceComponent: NeuroGraph {
                        inline: true                       // 檢測時不閃(見 NeuroGraph.inline)
                        compact: page.mix > 0.5
                        tools: !compact
                        topInset: Math.round((bar.height + 12) * (1 - page.mix))
                        rightInset: compact || !page.miniShown ? 0 : slot.width + 26
                        legendOpen: false
                        showTrackButton: false
                        track: page.followTrack
                    }
                }
            }
            // 正在處理(鏡頭跟著正在檢查的檔案)。k = 1 在小視窗,k = 0 佔滿
            Item {
                id: followMask
                x: followHolder.x; y: followHolder.y; width: followHolder.width; height: followHolder.height
                layer.enabled: true
                visible: false
                Rectangle { anchors.fill: parent; radius: Constants.radius + 4 }
            }
            Item {
                id: followHolder
                readonly property real k: 1 - page.mix
                x: slot.x * k
                y: slot.y * k
                width: scene.width + (slot.width - scene.width) * k
                height: scene.height + (slot.height - scene.height) * k
                z: page.swapped ? 1 : 2
                opacity: page.scanning ? 1 - k * (1 - page.miniK) : 0
                scale: 1 - 0.08 * k * (1 - page.miniK)
                transformOrigin: Item.TopRight
                visible: opacity > 0.01
                clip: k > 0
                // 縮小時把四個角裁成圓角(圖本身是方的),才不會從外框的圓角露出來
                layer.enabled: k > 0
                layer.effect: MultiEffect { maskEnabled: true; maskSource: followMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0 }
                Rectangle { anchors.fill: parent; radius: Constants.radius + 4; color: Constants.panelDeep; opacity: followHolder.k }
                // 標題(正在處理、檔名)由這張圖自己畫在左上角
                Loader {
                    anchors.fill: parent
                    // 第一次看到這一頁才建立,建立之後就留著:檢測完成、這一頁被藏起來的那一刻刪掉立體圖,
                    // Qt 會去取已經不存在的視窗的縮放比例而崩潰(從檢測台開始檢測必定發生;第 10 輪引入,2026-11-30 修正)
                    active: page.graphsMade
                    sourceComponent: NeuroGraph {
                        follow: true
                        inline: false                      // 小視窗外面有圓角遮罩(layer),直接畫進畫面的方式在遮罩裡畫不出來,維持原本的畫法
                        tools: false
                        topInset: Math.round((bar.height + 12) * page.mix)
                    }
                }
            }
            // 小視窗四周的白色光暈:把它和後面的場景分開。夾在兩張圖中間,所以只露出四周那一圈
            RectangularShadow {
                x: slot.x; y: slot.y
                width: slot.width; height: slot.height
                z: 1.5
                radius: Constants.radius + 4
                blur: 22
                spread: 2
                color: Constants.alpha(Constants.white, 0.55)
                opacity: page.miniK
                visible: opacity > 0.01
            }
        }

        // ---- 上方:這次的檢測、進度、步驟 ----
        Rectangle {
            id: bar
            x: 12; y: 12
            width: parent.width - 24
            height: 78
            radius: Constants.radius + 4
            color: Constants.glass
            border.width: 1
            border.color: Constants.tint(Constants.primary, 0.18)

            // 檢測方式與範圍:兩個標籤,不是一行字
            Row {
                id: tags
                x: 16; y: 12
                spacing: 8
                Rectangle {
                    readonly property color tone: Constants.modeColor(page.scanning ? (page.purpose.mode || "") : Backend.scanMode)
                    width: modeText.implicitWidth + 22; height: 26; radius: 13
                    color: Constants.tint(tone, 0.18)
                    border.width: 1
                    border.color: Constants.tint(tone, 0.5)
                    Txt {
                        id: modeText
                        anchors.centerIn: parent
                        text: page.scanning ? (page.purpose.modeName || "") : (Backend.lastScanTitle.split(" · ")[0] || qsTr("檢測過程"))
                        font.pixelSize: Constants.sizeSmall
                        font.weight: Font.Bold
                        color: parent.tone
                    }
                }
                Rectangle {
                    visible: scopeText.text !== ""
                    width: scopeText.implicitWidth + 20; height: 26; radius: 13
                    color: Constants.raised
                    Txt {
                        id: scopeText
                        anchors.centerIn: parent
                        text: page.scanning ? (page.purpose.scope || "") : (Backend.lastScanTitle.split(" · ")[1] || "")
                        font.pixelSize: Constants.sizeSmall
                        color: Constants.inkMuted
                    }
                }
                Txt {
                    anchors.verticalCenter: parent.verticalCenter
                    text: Backend.projectName
                    font.pixelSize: Constants.sizeLead
                    font.weight: Font.Bold
                }
                // 說明收在這裡:目的、範圍、AI 要審查多少、要確認哪些問題
                Item {
                    id: infoDot
                    visible: page.scanning && (page.purpose.lines || []).length > 0
                    anchors.verticalCenter: parent.verticalCenter
                    width: 22; height: 22
                    Icon { anchors.centerIn: parent; glyph: Constants.icoInfo; size: 17; color: infoHover.hovered ? Constants.primary : Constants.inkMuted }
                    HoverHandler { id: infoHover }
                }
            }
            // 右邊:跟著檢測、時間、百分比
            Row {
                anchors.right: parent.right
                anchors.rightMargin: 16
                y: 10
                spacing: 16
                AbstractButton {
                    id: trackChip
                    visible: page.scanning
                    anchors.verticalCenter: parent.verticalCenter
                    height: 28
                    leftPadding: 12; rightPadding: 12
                    hoverEnabled: true
                    Accessible.name: qsTr("只看正在檢查的檔案")
                    ToolTip.visible: hovered
                    ToolTip.delay: 400
                    ToolTip.text: qsTr("開:大圖只亮正在檢查的檔案和跟它有關的檔案")
                    onClicked: page.followTrack = !page.followTrack
                    background: Rectangle {
                        radius: 14
                        color: page.followTrack ? Constants.tint(Constants.primary, 0.2) : trackChip.hovered ? Constants.hover : "transparent"
                        border.width: trackChip.visualFocus ? 2 : 1
                        border.color: page.followTrack ? Constants.primary : Constants.line
                    }
                    contentItem: Row {
                        spacing: 7
                        Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4
                                    color: page.followTrack ? Constants.primary : "transparent"; border.width: 1
                                    border.color: page.followTrack ? Constants.primary : Constants.inkFaint }
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("跟著檢測"); font.pixelSize: Constants.sizeTiny; color: page.followTrack ? Constants.primary : Constants.inkMuted }
                    }
                }
                Txt {
                    id: scanTime
                    anchors.verticalCenter: parent.verticalCenter
                    font.family: Constants.numberFamily
                    font.pixelSize: Constants.sizeSmall
                    color: Constants.inkMuted
                    // 檢測中:百分比旁邊顯示已經跑了多久(例如「經過 2:15」);做完才顯示實際花了多久
                    text: page.scanning ? qsTr("經過 %1").arg(page.clockText(page.elapsedSeconds))
                        : Backend.lastDuration !== "" ? qsTr("花了 %1").arg(Backend.lastDuration) : ""
                    visible: text !== ""
                }
                Text {
                    textFormat: Text.PlainText
                    visible: page.scanning
                    anchors.verticalCenter: parent.verticalCenter
                    text: Math.round(Backend.stagePercent * 100) + "%"
                    font.family: Constants.numberFamily
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    color: Constants.primary
                }
            }

            // 八個步驟:一排小圓點,正在做的那一步旁邊寫名稱與目前在做什麼
            Row {
                id: strip
                x: 16
                y: 46
                height: 22
                spacing: 0
                Repeater {
                    model: page.stages.length
                    delegate: Item {
                        id: thumb
                        required property int index
                        readonly property var modelData: page.stages[index] || ({ "state": "waiting" })
                        readonly property string state_: modelData.state
                        readonly property bool running: state_ === "running"
                        width: index === page.stages.length - 1 ? 22 : 36
                        height: 22
                        Rectangle {
                            visible: thumb.index < page.stages.length - 1
                            x: 22; y: 10
                            width: 14; height: 2
                            color: thumb.state_ === "done" ? Constants.ok : Constants.line
                        }
                        Rectangle {
                            width: 22; height: 22; radius: 11
                            color: thumb.state_ === "done" ? Constants.ok : thumb.running ? Constants.primarySoft : "transparent"
                            border.width: thumb.state_ === "done" ? 0 : 1
                            border.color: thumb.running ? Constants.primary : dotHover.hovered ? Constants.inkMuted : Constants.line
                            Icon { anchors.centerIn: parent; visible: thumb.state_ === "done"; glyph: Constants.icoCheck; size: 10; color: Constants.primaryText }
                            Text {
                                textFormat: Text.PlainText
                                anchors.centerIn: parent
                                visible: thumb.state_ !== "done"
                                text: thumb.state_ === "skipped" ? "–" : thumb.index + 1
                                font.family: Constants.numberFamily
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                color: thumb.running ? Constants.primary : Constants.inkFaint
                            }
                            HoverHandler {
                                id: dotHover
                                onHoveredChanged: page.hoveredStage = hovered ? thumb.index : page.hoveredStage === thumb.index ? -1 : page.hoveredStage
                            }
                        }
                    }
                }
            }
            Txt {
                id: nowName
                anchors.left: strip.right
                anchors.leftMargin: 16
                anchors.verticalCenter: strip.verticalCenter
                visible: page.runningIndex >= 0
                text: page.runningIndex >= 0 ? page.stages[page.runningIndex].name : ""
                font.pixelSize: Constants.sizeSmall
                font.weight: Font.DemiBold
            }
            Txt {
                anchors.left: nowName.visible ? nowName.right : strip.right
                anchors.leftMargin: nowName.visible ? 10 : 16
                anchors.right: parent.right
                anchors.rightMargin: 16
                anchors.verticalCenter: strip.verticalCenter
                elide: Text.ElideRight
                color: Constants.inkMuted
                font.pixelSize: Constants.sizeTiny
                text: {
                    if (page.runningIndex < 0)
                        return page.scanning ? Backend.stage : ""
                    var st = page.stages[page.runningIndex]
                    return (st.total > 1 ? st.done + " / " + st.total + "  " : "") + (st.detail || "")
                }
            }
            // 整體進度:貼在這一條的底邊
            Rectangle {
                visible: page.scanning
                x: 14
                anchors.bottom: parent.bottom
                width: parent.width - 28
                height: 2
                radius: 1
                color: Constants.line
                Rectangle {
                    width: Math.max(4, parent.width * Backend.stagePercent)
                    height: parent.height
                    radius: 1
                    color: Constants.primary
                    Behavior on width { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.travel; easing.type: Easing.OutCubic } }
                }
            }
        }

        // ---- 右上的小視窗:外框與兩個按鈕(交換、收起)。裡面是哪一張圖由上面的 mix 決定 ----
        Rectangle {
            id: mini
            x: slot.x; y: slot.y
            width: slot.width; height: slot.height
            radius: Constants.radius + 4
            color: "transparent"
            border.width: 1
            border.color: Constants.alpha(Constants.white, 0.62)
            opacity: page.miniK
            scale: 1 - 0.08 * (1 - page.miniK)
            transformOrigin: Item.TopRight
            visible: opacity > 0.01
            Txt {
                x: 16; y: 14
                opacity: page.mix
                visible: opacity > 0.01
                text: qsTr("整張圖")
                color: Constants.inkMuted
                font.pixelSize: Constants.sizeTiny
            }
            AbstractButton {
                id: swapButton
                anchors.right: parent.right
                anchors.rightMargin: 34
                y: 4
                width: 24; height: 24
                hoverEnabled: true
                Accessible.name: qsTr("把小視窗和中間的圖對調")
                ToolTip.visible: hovered
                ToolTip.delay: 400
                ToolTip.text: page.swapped ? qsTr("換回來:整張圖放中間") : qsTr("交換:把正在處理放到中間")
                onClicked: page.wantSwap = !page.wantSwap
                background: Rectangle { radius: 12; color: swapButton.hovered ? Constants.hover : Constants.glassLight
                                        border.width: swapButton.visualFocus ? 2 : 0; border.color: Constants.focus }
                contentItem: Icon {
                    glyph: Constants.icoSwap; size: 12
                    color: swapButton.hovered || page.swapped ? Constants.primary : Constants.inkMuted
                    // 圖示跟著交換轉半圈:按下去看得到「對調」這件事
                    rotation: page.mix * 180
                }
            }
            AbstractButton {
                id: miniClose
                anchors.right: parent.right
                anchors.rightMargin: 6
                y: 4
                width: 24; height: 24
                hoverEnabled: true
                Accessible.name: qsTr("收起小視窗")
                onClicked: page.miniOpen = false
                background: Rectangle { radius: 12; color: miniClose.hovered ? Constants.hover : Constants.glassLight }
                contentItem: Icon { glyph: Constants.icoCancel; size: 9; color: Constants.inkMuted }
            }
        }
        // 小視窗收起來之後:一個小按鈕叫回來
        AbstractButton {
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("正在處理")
            visible: page.scanning && !page.miniOpen
            anchors.right: parent.right
            anchors.rightMargin: 12
            anchors.top: bar.bottom
            anchors.topMargin: 10
            height: 30
            leftPadding: 12; rightPadding: 12
            hoverEnabled: true
            onClicked: page.miniOpen = true
            background: Rectangle { radius: 15; color: parent.hovered ? Constants.hover : Constants.glass
                                    border.width: parent.visualFocus ? 2 : 1; border.color: parent.visualFocus ? Constants.focus : Constants.line }
            contentItem: Row {
                spacing: 6
                Icon { anchors.verticalCenter: parent.verticalCenter; glyph: Constants.icoFocus; size: 12; color: Constants.primary }
                Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("正在處理"); font.pixelSize: Constants.sizeTiny }
            }
        }

        // ---- 右下:檢測過程。平常一行,展開看全部 ----
        Rectangle {
            id: logPanel
            anchors.right: parent.right
            anchors.rightMargin: 12
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 12
            width: Math.min(520, Math.round(parent.width * 0.38))
            height: page.logOpen ? Math.min(360, parent.height - bar.height - (page.miniShown ? slot.height + 20 : 0) - 60) : 44
            radius: Constants.radius + 4
            color: Constants.alpha(Constants.glassInk, 0.88)
            border.width: 1
            border.color: Constants.tint(Constants.primary, 0.18)
            clip: true
            Behavior on height {
                NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.travel
                                  easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve }
            }

            AbstractButton {
                id: logHead
                width: parent.width
                height: 44
                hoverEnabled: true
                Accessible.name: page.logOpen ? qsTr("收起檢測過程") : qsTr("展開檢測過程")
                onClicked: { page.logOpen = !page.logOpen; logView.following = true; Qt.callLater(logView.positionViewAtEnd) }
                background: Rectangle { color: logHead.hovered ? Constants.tint(Constants.ink, 0.04) : "transparent" }
                contentItem: Item {
                    Icon { id: logIcon; x: 14; anchors.verticalCenter: parent.verticalCenter; glyph: Constants.icoTimeline; size: 14; color: Constants.primary }
                    Txt {
                        id: logTitle
                        anchors.left: logIcon.right
                        anchors.leftMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("檢測過程")
                        font.pixelSize: Constants.sizeSmall
                        font.weight: Font.Bold
                    }
                    // 收起時:標題旁邊顯示最新的一行
                    Txt {
                        anchors.left: logTitle.right
                        anchors.leftMargin: 12
                        anchors.right: chevron.left
                        anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        elide: Text.ElideRight
                        font.pixelSize: Constants.sizeTiny
                        color: Constants.inkMuted
                        text: page.logOpen ? Constants.plural(qsTr("%1 筆").arg(Backend.scanLog.count))
                            : Backend.scanLog.count === 0 ? qsTr("還沒有檢測過")
                            : page.scanning ? (page.runningIndex >= 0 ? (page.stages[page.runningIndex].detail || page.stages[page.runningIndex].name) : Backend.stage)
                            : Constants.plural(qsTr("%1 筆,按一下看全部").arg(Backend.scanLog.count))
                    }
                    Icon {
                        id: chevron
                        anchors.right: parent.right
                        anchors.rightMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: Constants.icoChevronDown
                        size: 11
                        rotation: page.logOpen ? 0 : 180
                        Behavior on rotation { NumberAnimation { duration: Backend.reduceMotion ? 0 : 200 } }
                    }
                }
            }

            ListView {
                id: logView
                // 預設一直跟著最新一筆;使用者往上捲時暫停,回到底部再繼續
                property bool following: true
                visible: page.logOpen
                anchors.fill: parent
                anchors.topMargin: 44
                anchors.bottomMargin: 8
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                model: Backend.scanLog
                onCountChanged: if (following) positionViewAtEnd()
                onMovementEnded: following = atYEnd
                onVisibleChanged: if (visible) { following = true; positionViewAtEnd() }

                delegate: Item {
                    id: line
                    required property string time
                    required property string stage
                    required property string level
                    required property string text
                    width: ListView.view.width
                    height: Math.max(24, message.implicitHeight + 8)
                    Rectangle {
                        anchors.fill: parent
                        visible: line.level === "stage" || line.level === "result"
                        color: Constants.tint(line.level === "stage" ? Constants.primary : Constants.ok, 0.07)
                    }
                    Text { x: 14; y: 5; text: line.time; font.family: Constants.codeFamily; font.pixelSize: 11; color: Constants.inkFaint }
                    Rectangle {
                        x: 78; y: 9
                        width: 6; height: 6; radius: 3
                        color: line.level === "found" ? Constants.high : line.level === "warn" ? Constants.critical
                             : line.level === "result" ? Constants.ok : line.level === "stage" ? Constants.primary : Constants.inkFaint
                    }
                    Txt {
                        id: message
                        x: 94; y: 4
                        width: parent.width - x - 14
                        text: line.text
                        wrapMode: Text.WrapAnywhere
                        font.pixelSize: Constants.sizeTiny
                        font.weight: line.level === "stage" || line.level === "result" ? Font.DemiBold : Font.Normal
                        color: line.level === "found" ? Constants.high : line.level === "warn" ? Constants.critical
                             : line.level === "item" ? Constants.inkMuted : Constants.ink
                    }
                }
            }
        }

        // ---- i 的說明:滑鼠移過去才出現 ----
        Rectangle {
            id: infoCard
            // 抵達:淡入,同時從下面 6 像素移到定位;滑鼠離開時淡出。最後停在整數的位置
            readonly property bool shown: infoHover.hovered
            visible: opacity > 0.01
            opacity: shown ? 1 : 0
            z: 20
            x: bar.x + 16
            y: bar.y + 44 + (shown ? 0 : 6)
            Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick; easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve } }
            Behavior on y { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick; easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve } }
            width: Math.min(620, scene.width - 60)
            height: infoColumn.height + 26
            radius: Constants.radius + 2
            color: Constants.raised
            border.width: 1
            border.color: Constants.line
            Column {
                id: infoColumn
                x: 16; y: 13
                width: parent.width - 32
                spacing: 6
                Txt { text: (page.purpose.modeName || "") + " · " + (page.purpose.scope || ""); font.weight: Font.Bold }
                Txt { width: parent.width; wrapMode: Text.WordWrap; font.pixelSize: Constants.sizeSmall; color: Constants.inkMuted; text: page.purpose.scopeHint || "" }
                Repeater {
                    model: page.purpose.lines || []
                    delegate: Txt {
                        required property string modelData
                        width: infoColumn.width
                        wrapMode: Text.WordWrap
                        lineHeight: 1.35
                        font.pixelSize: Constants.sizeSmall
                        text: modelData
                    }
                }
                Txt {
                    width: parent.width
                    visible: (page.purpose.waitingList || []).length > 0
                    wrapMode: Text.WordWrap
                    lineHeight: 1.35
                    font.pixelSize: Constants.sizeSmall
                    color: Constants.phaseCheck
                    text: qsTr("要確認的問題:") + (page.purpose.waitingList || []).join(";")
                }
            }
        }

        // ---- 步驟的說明:滑鼠移到圓點上才出現 ----
        Rectangle {
            id: tip
            readonly property var st: page.hoveredStage >= 0 ? page.stages[page.hoveredStage] : null
            visible: st !== null
            opacity: st !== null ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
            // 從一個步驟移到另一個步驟時,說明是滑過去的,不是在新位置重新出現
            Behavior on x { enabled: tip.visible; NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick; easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve } }
            z: 20
            x: Math.min(scene.width - width - 16, bar.x + 16 + Math.max(0, page.hoveredStage) * 36 - 6)
            y: bar.y + bar.height + 6
            width: 340
            height: tipBody.height + 24
            radius: Constants.radius + 2
            color: Constants.raised
            border.width: 1
            border.color: Constants.line
            Column {
                id: tipBody
                x: 14; y: 12
                width: parent.width - 28
                spacing: 4
                Txt { width: parent.width; text: tip.st ? (page.hoveredStage + 1) + "  " + tip.st.name : ""; font.weight: Font.Bold }
                Txt {
                    width: parent.width
                    font.pixelSize: Constants.sizeTiny
                    color: tip.st === null ? Constants.inkMuted : tip.st.state === "done" ? Constants.ok
                         : tip.st.state === "running" ? Constants.primary : Constants.inkMuted
                    text: tip.st === null ? ""
                        : tip.st.state === "done" ? Constants.plural(qsTr("完成,花了 %1 秒").arg(tip.st.seconds.toFixed(1)))
                        : tip.st.state === "running" ? (tip.st.total > 1 ? qsTr("進行中,%1 / %2").arg(tip.st.done).arg(tip.st.total) : qsTr("進行中"))
                        : tip.st.state === "skipped" ? qsTr("跳過") : qsTr("還沒開始")
                }
                Txt {
                    width: parent.width
                    visible: text !== ""
                    wrapMode: Text.WordWrap
                    lineHeight: 1.35
                    color: Constants.inkMuted
                    font.pixelSize: Constants.sizeSmall
                    text: tip.st === null ? "" : tip.st.result !== "" ? tip.st.result : (tip.st.detail || "")
                }
            }
        }
    }
}
