import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 檢測版次:每一次檢測都留著。平常不佔空間,按頁首的版次才從右邊滑進來;選一版就換成那一版的結果。
Item {
    id: drawer

    property bool shown: false
    function open() { shown = true; list.positionViewAtBeginning() }
    function close() { shown = false }

    // 新的在上面
    readonly property var versions: Backend.history.slice().reverse()

    anchors.fill: parent
    visible: shown || panel.x < drawer.width
    z: 50

    // 背後變暗,點一下關閉
    Rectangle {
        anchors.fill: parent
        color: Constants.scrim
        opacity: drawer.shown ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
        MouseArea { Accessible.role: Accessible.Button; Accessible.name: qsTr("關閉"); anchors.fill: parent; onClicked: drawer.close() }
    }

    Rectangle {
        id: panel
        width: 400
        height: parent.height
        x: drawer.shown ? drawer.width - width : drawer.width
        color: Constants.card
        border.width: 1
        border.color: Constants.line
        Behavior on x {
            NumberAnimation {
                duration: Backend.reduceMotion ? 0 : Constants.travel
                easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
            }
        }
        MouseArea { anchors.fill: parent }            // 擋住點擊,不要穿到後面關掉

        Txt {
            id: heading
            x: 24
            y: 24
            text: qsTr("檢測版次")
            font.pixelSize: Constants.sizeTitle
            font.weight: Font.Bold
        }
        Txt {
            x: 24
            anchors.top: heading.bottom
            anchors.topMargin: 4
            color: Constants.inkMuted
            font.pixelSize: Constants.sizeSmall
            text: Constants.plural(qsTr("共 %1 版。選一版,所有頁面都換成那一次的結果。").arg(drawer.versions.length))
        }
        ActionButton {
            anchors.right: parent.right
            anchors.rightMargin: 16
            y: 18
            implicitHeight: 32
            glyph: Constants.icoCancel
            text: qsTr("關閉")
            onClicked: drawer.close()
        }

        ListView {
            id: list
            anchors.fill: parent
            anchors.topMargin: 92
            anchors.bottomMargin: 12
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: drawer.versions
            focus: drawer.shown
            Keys.onEscapePressed: drawer.close()

            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: qsTr("第 %1 版").arg(row.modelData.version)
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, row, null, -1) }
                id: row
                required property var modelData
                width: ListView.view.width
                height: 62
                hoverEnabled: true

                background: Rectangle {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    radius: Constants.radius
                    color: row.modelData.current ? Constants.thumb : row.hovered ? Constants.hover : "transparent"
                    border.width: row.visualFocus ? 2 : 0
                    border.color: Constants.focus
                    Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                }
                contentItem: Item {
                    Txt {
                        id: versionText
                        x: 24
                        y: 11
                        text: qsTr("第 %1 版").arg(row.modelData.version)
                        font.weight: Font.Bold
                    }
                    Txt {
                        anchors.left: versionText.right
                        anchors.leftMargin: 10
                        anchors.baseline: versionText.baseline
                        visible: row.modelData.current
                        text: qsTr("目前顯示")
                        color: Constants.primary
                        font.pixelSize: Constants.sizeTiny
                    }
                    Txt {
                        x: 24
                        y: 35
                        color: Constants.inkMuted
                        font.pixelSize: Constants.sizeTiny
                        text: row.modelData.finishedAt
                              + (Constants.tx(row.modelData.modeLabel) ? qsTr(",%1檢測").arg(Constants.tx(row.modelData.modeLabel)) : "")
                              + ((row.modelData.open || 0) > 0 ? qsTr(",還沒處理 %1 個").arg(row.modelData.open) : qsTr(",都處理了"))
                    }
                    Text {
                        textFormat: Text.PlainText
                        anchors.right: parent.right
                        anchors.rightMargin: 26
                        anchors.verticalCenter: parent.verticalCenter
                        text: row.modelData.grade || ""
                        font.family: Constants.numberFamily
                        font.pixelSize: 24
                        font.weight: Font.Bold
                        color: Constants.gradeColor(row.modelData.grade || "")
                    }
                }
                onClicked: {
                    drawer.close()
                    if (!modelData.current)
                        Backend.loadScanSmooth(modelData.id)
                }
            }
        }
    }
}
