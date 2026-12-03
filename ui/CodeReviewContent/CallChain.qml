import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 呼叫鏈:選一個函式,左邊是誰呼叫它(往上三層),右邊是它呼叫誰(往下三層)。
// 回答「改這個函式會影響到誰」與「這個函式出錯,可能是哪裡來的」。點任何一個函式,就改成以它為中心。
Item {
    id: view

    readonly property var chain: Backend.callChainData
    readonly property bool has: chain.name !== undefined
    property var hits: []

    // 選函式:可以打字找,也可以按右邊的箭頭打開清單往下捲著選
    Item {
        id: finder
        x: 24
        y: 18
        z: 10
        width: 420
        height: box.height
        property bool open: false
        onOpenChanged: if (open) refresh()          // 每次打開都重新列,搜尋字或專案換了也對
        function pick(row) {
            Backend.selectCallChain(row.path, row.index)
            open = false
            box.focus = false
        }
        function refresh() { view.hits = Backend.searchFunctions(box.text) }

        Field {
            id: box
            width: parent.width
            rightPadding: 44
            placeholderText: view.has ? view.chain.name + qsTr("(輸入或按右邊的箭頭換一個)") : qsTr("輸入函式名稱,或按右邊的箭頭選")
            onTextChanged: { finder.refresh(); finder.open = true }
            onActiveFocusChanged: if (activeFocus) { finder.refresh(); finder.open = true }
            onAccepted: if (view.hits.length > 0) finder.pick(view.hits[0])
            Keys.onDownPressed: { finder.open = true; list.forceActiveFocus(); list.currentIndex = 0 }
            Keys.onEscapePressed: finder.open = false
        }
        AbstractButton {
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("打開或收起函式清單")
            id: arrow
            anchors.right: box.right
            anchors.verticalCenter: box.verticalCenter
            width: 40
            height: box.height
            hoverEnabled: true
            onClicked: {
                if (!finder.open)
                    finder.refresh()
                finder.open = !finder.open
            }
            background: Rectangle { radius: Constants.radius; color: arrow.hovered ? Constants.hover : "transparent" }
            contentItem: Txt {
                text: finder.open ? "▴" : "▾"
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                muted: true
            }
        }
        Rectangle {
            id: dropdown
            visible: finder.open
            anchors.top: box.bottom
            anchors.topMargin: 4
            width: box.width
            height: Math.min(380, Math.max(44, list.contentHeight + 12))
            radius: Constants.radius
            color: Constants.card
            border.width: 1
            border.color: Constants.line
            Txt {
                anchors.centerIn: parent
                visible: view.hits.length === 0
                muted: true
                font.pixelSize: Constants.sizeSmall
                text: box.text === "" ? qsTr("這個專案沒有找到函式") : qsTr("沒有符合的函式")
            }
            ListView {
                id: list
                anchors.fill: parent
                anchors.margins: 6
                clip: true
                model: view.hits
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                keyNavigationEnabled: true
                Keys.onReturnPressed: if (currentIndex >= 0) finder.pick(view.hits[currentIndex])
                Keys.onEscapePressed: finder.open = false
                // 同一個檔案的函式排在一起:檔案換了就在上面寫一行檔名
                section.property: "path"
                section.delegate: Txt {
                    required property string section
                    width: list.width
                    topPadding: 6
                    leftPadding: 8
                    bottomPadding: 2
                    text: section
                    color: Constants.primary
                    font.pixelSize: 11
                    elide: Text.ElideMiddle
                }
                delegate: AbstractButton {
                    Accessible.role: Accessible.ListItem
                    Accessible.name: hit.modelData.name
                    id: hit
                    required property var modelData
                    required property int index
                    width: list.width - 10
                    height: 30
                    hoverEnabled: true
                    onClicked: finder.pick(modelData)
                    background: Rectangle {
                        radius: Constants.radius
                        color: hit.hovered || list.currentIndex === hit.index && list.activeFocus ? Constants.hover
                             : view.has && view.chain.path === hit.modelData.path && view.chain.index === hit.modelData.index ? Constants.primarySoft
                             : "transparent"
                    }
                    contentItem: Item {
                        Txt {
                            x: 18
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 90
                            elide: Text.ElideRight
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeSmall
                            text: hit.modelData.name
                        }
                        Txt {
                            anchors.right: parent.right
                            anchors.rightMargin: 8
                            anchors.verticalCenter: parent.verticalCenter
                            color: Constants.inkFaint
                            font.pixelSize: 11
                            text: qsTr("第 %1 行").arg(hit.modelData.line)
                        }
                    }
                }
            }
        }
        Txt {
            anchors.left: box.right
            anchors.leftMargin: 14
            anchors.verticalCenter: box.verticalCenter
            visible: !finder.open
            color: Constants.inkFaint
            font.pixelSize: Constants.sizeTiny
            text: Constants.plural(qsTr("共 %1 個函式").arg(Backend.searchFunctions("").length))
        }
    }
    // 打開清單時,點清單以外的地方就收起來
    MouseArea {
        Accessible.role: Accessible.Button
        Accessible.name: qsTr("關閉")
        anchors.fill: parent
        z: 5
        visible: finder.open
        onClicked: finder.open = false
    }

    Txt {
        anchors.centerIn: parent
        visible: !view.has
        width: 520
        wrapMode: Text.WordWrap
        horizontalAlignment: Text.AlignHCenter
        muted: true
        lineHeight: 1.5
        text: qsTr("在左上角搜尋一個函式。\n會列出誰呼叫它、它呼叫誰,各往外三層。\n只有 Python;用字串或框架間接呼叫的看不到。")
    }

    Item {
        visible: view.has
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.topMargin: 76
        anchors.margins: 24

        readonly property real columnW: (width - centre.width - 80) / 2

        // 中間:選到的函式
        Rectangle {
            id: centre
            anchors.horizontalCenter: parent.horizontalCenter
            y: 30
            width: 320
            height: 64
            radius: Constants.radius
            color: Constants.primarySoft
            border.width: 2
            border.color: Constants.primary
            Txt {
                id: centreName
                anchors.horizontalCenter: parent.horizontalCenter
                y: 10
                width: Math.min(implicitWidth, 320)
                elide: Text.ElideMiddle
                text: view.chain.name || ""
                font.family: Constants.codeFamily
                font.weight: Font.Bold
            }
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 36
                width: Math.min(implicitWidth, 320)
                elide: Text.ElideMiddle
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: (view.chain.path || "") + ":" + (view.chain.line || "")
            }
        }
        Repeater {
            model: [{ "title": qsTr("誰呼叫它(改了它,這些可能受影響)"), "rows": view.chain.callers || [], "left": true, "none": qsTr("找不到呼叫它的函式。它可能是入口、被框架呼叫,或是沒人用;可以到「功能地圖」看哪個畫面用到它。") },
                    { "title": qsTr("它呼叫誰(這些出錯,它也會出錯)"), "rows": view.chain.callees || [], "left": false, "none": qsTr("它沒有呼叫專案裡的其他函式。") }]
            delegate: Item {
                id: side
                required property var modelData
                x: modelData.left ? 0 : parent.width - width
                width: parent.columnW
                height: parent.height
                Txt {
                    id: sideTitle
                    text: side.modelData.title + "  " + side.modelData.rows.length
                    font.weight: Font.Bold
                    font.pixelSize: Constants.sizeSmall
                    color: Constants.primary
                }
                Txt {
                    anchors.top: sideTitle.bottom
                    anchors.topMargin: 10
                    width: parent.width
                    visible: side.modelData.rows.length === 0
                    wrapMode: Text.WordWrap
                    muted: true
                    font.pixelSize: Constants.sizeSmall
                    text: side.modelData.none
                }
                ListView {
                    anchors.top: sideTitle.bottom
                    anchors.topMargin: 10
                    anchors.bottom: parent.bottom
                    width: parent.width
                    clip: true
                    spacing: 4
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    model: side.modelData.rows
                    delegate: AbstractButton {
                        Accessible.role: Accessible.ListItem
                        Accessible.name: row.modelData.name
                        id: row
                        required property var modelData
                        // 離得越遠的縮排越多:第一層是直接呼叫,第二層是隔一個函式
                        x: side.modelData.left ? 0 : (modelData.level - 1) * 22
                        width: ListView.view.width - (modelData.level - 1) * 22 - 10
                        height: 40
                        hoverEnabled: true
                        onClicked: Backend.selectCallChain(modelData.path, modelData.index)
                        Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, row, null, -1) }
                        background: Rectangle {
                            radius: Constants.radius
                            color: row.hovered ? Constants.hover : Constants.raised
                            border.width: row.visualFocus ? 2 : 0
                            border.color: Constants.focus
                            Rectangle { width: 3; height: parent.height; radius: 1.5; color: Constants.tint(Constants.primary, 1 - (row.modelData.level - 1) * 0.3) }
                        }
                        contentItem: Item {
                            Txt {
                                x: 12; y: 3
                                width: parent.width - 60
                                elide: Text.ElideMiddle
                                text: row.modelData.name
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeSmall
                            }
                            Txt {
                                x: 12; y: 21
                                width: parent.width - 60
                                elide: Text.ElideMiddle
                                color: Constants.inkFaint
                                font.pixelSize: 11
                                text: row.modelData.path + ":" + row.modelData.line
                            }
                            Txt {
                                anchors.right: parent.right
                                anchors.rightMargin: 10
                                anchors.verticalCenter: parent.verticalCenter
                                color: Constants.inkFaint
                                font.pixelSize: 11
                                text: qsTr("第 %1 層").arg(row.modelData.level)
                            }
                        }
                    }
                }
            }
        }
    }
}
