import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 側欄:所有專案、專案管制表、專案清單、設定。選取的底色是同一塊,在項目之間滑動,不是各自亮起。
// 可以收成一條只有圖示的窄欄:選了專案之後自動收起,把空間讓給內容;最上面的按鈕隨時可以再展開。
// 收起時留下:展開鈕、所有專案、管制表、每個專案(名稱的第一個字,外圈是評級的顏色)、新增專案、設定。
Item {
    id: sidebar

    readonly property bool collapsed: Backend.sidebarCollapsed
    readonly property int railWidth: 68
    // 展開的程度:1 完全展開、0 完全收起。寬度與文字的透明度都跟著它,所以收放是一個連續的動作
    property real open: collapsed ? 0 : 1
    Behavior on open {
        NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.travel
                          easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve }
    }
    width: railWidth + (Constants.sidebarWidth - railWidth) * open
    // 收放完成之後的寬度。右邊的內容只照這個寬度排一次版,動畫期間整塊平移,不會每一格都重排
    readonly property int targetWidth: collapsed ? railWidth : Constants.sidebarWidth

    // 目前選到哪一項:"projects"、"control"、"settings",或專案的路徑
    readonly property string currentKey: Backend.page === "projects" ? "projects"
                                       : Backend.page === "control" ? "control"
                                       : Backend.page === "knowledge" ? "knowledge"
                                       : Backend.page === "tutorial" ? "tutorial"
                                       : Backend.page === "settings" ? "settings"
                                       : Backend.projectPath
    property real markY: 0
    property real markH: 0
    property bool markShown: false

    function place(item) {
        var spot = item.mapToItem(sidebar, 0, 0)
        markY = spot.y
        markH = item.height
        markShown = true
    }

    component Entry: AbstractButton {
        id: entry

        property string key: ""
        property string glyph: ""
        property string trailing: ""
        property color trailingColor: Constants.inkMuted
        property color dot: "transparent"
        property string initial: ""           // 收起時縮圖上的字(專案名稱的頭一兩個字)
        // 縮圖的底色:由名稱算出來的色相,同一個專案永遠是同一個顏色
        readonly property real hue: {
            var h = 7
            for (var i = 0; i < text.length; i++)
                h = (h * 31 + text.charCodeAt(i)) % 9973
            return (175 + ((h * 0.6180339) % 1) * 120) / 360                        // 只用青、藍、紫這一段:紅與綠留給評級
        }
        property real progress: -1          // 0 到 1:這個專案正在檢測;-1:沒有
        readonly property bool current: key !== "" && sidebar.currentKey === key

        width: sidebar.width - 24
        x: ListView.view ? 0 : 12
        height: 38
        hoverEnabled: true
        Accessible.name: text
        ToolTip.visible: hovered && sidebar.open < 0.5
        ToolTip.delay: 250
        ToolTip.text: text + (trailing !== "" ? "  " + trailing : "")

        // 等版面排好再量位置(清單裡的項目剛建立時還在 0)
        function settle() {
            if (current)
                Qt.callLater(function () {
                    if (typeof sidebar !== "undefined" && sidebar && entry && entry.current)
                        sidebar.place(entry)
                })
        }
        onCurrentChanged: settle()
        onYChanged: settle()
        Component.onCompleted: settle()

        background: Rectangle {
            radius: Constants.radius
            color: entry.hovered && !entry.current ? Constants.hover : "transparent"
            border.width: entry.visualFocus ? 2 : 0
            border.color: Constants.focus
            Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
        }
        contentItem: Item {
            clip: true
            Icon {
                x: 14
                anchors.verticalCenter: parent.verticalCenter
                visible: entry.glyph !== ""
                glyph: entry.glyph
                size: 16
                color: entry.current ? Constants.ink : Constants.inkMuted
            }
            // 專案:展開時是一個狀態點(評級的顏色)。
            // 收起時是一塊縮圖:圓角方塊,底色由專案名稱算出來(每個專案固定一個顏色,不會和評級的紅綠混在一起),
            // 上面是名稱的頭兩個字;右下角的小圓點才是評級。目前的專案多一圈亮邊
            Item {
                id: thumb
                readonly property real fold: 1 - sidebar.open          // 0 展開,1 收起
                x: 16 - 9 * fold
                anchors.verticalCenter: parent.verticalCenter
                visible: entry.glyph === ""
                width: 8 + 22 * fold; height: width
                Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: entry.dot
                    opacity: sidebar.open
                    visible: opacity > 0.02
                }
                Rectangle {
                    id: tile
                    anchors.fill: parent
                    radius: 9
                    opacity: thumb.fold
                    visible: opacity > 0.02
                    border.width: entry.current ? 2 : 1
                    border.color: entry.current ? Constants.ink : Constants.alpha(Constants.white, 0.14)
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.hsla(entry.hue, 0.52, entry.current || entry.hovered ? 0.48 : 0.40, 1) }
                        GradientStop { position: 1; color: Qt.hsla((entry.hue + 0.05) % 1, 0.58, 0.22, 1) }
                    }
                    Text {
                        textFormat: Text.PlainText
                        anchors.centerIn: parent
                        text: entry.initial
                        font.family: Constants.textFamily
                        font.pixelSize: entry.initial.length > 1 ? 13 : 15
                        font.weight: Font.Bold
                        font.letterSpacing: entry.initial.length > 1 ? -0.4 : 0
                        color: Constants.white
                    }
                    // 評級:右下角的小圓點,外面一圈底色把它和縮圖分開
                    Rectangle {
                        visible: entry.dot !== Constants.inkGhost
                        x: parent.width - 8; y: parent.height - 8
                        width: 12; height: 12; radius: 6
                        color: Constants.bg
                        Rectangle { anchors.centerIn: parent; width: 8; height: 8; radius: 4; color: entry.dot }
                    }
                }
            }
            Txt {
                x: 42
                width: Math.max(0, parent.width - 42 - tail.implicitWidth - 20)
                anchors.verticalCenter: parent.verticalCenter
                opacity: sidebar.open
                visible: opacity > 0.02
                text: entry.text
                elide: Text.ElideRight
                font.weight: entry.current ? Font.Bold : Font.Normal
                color: entry.enabled ? Constants.ink : Constants.inkFaint
            }
            Text {
                textFormat: Text.PlainText
                id: tail
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                opacity: sidebar.open
                visible: opacity > 0.02
                text: entry.trailing
                font.family: Constants.numberFamily
                font.pixelSize: Constants.sizeBody
                font.weight: Font.DemiBold
                color: entry.trailingColor
            }
            // 檢測進度:名稱下面一條細線
            Rectangle {
                visible: entry.progress >= 0
                x: 8
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 2
                width: parent.width - 16
                height: 2
                radius: 1
                color: Constants.line
                Rectangle {
                    width: parent.width * Math.max(0, Math.min(1, entry.progress))
                    height: parent.height
                    radius: 1
                    color: Constants.primary
                    Behavior on width { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.travel } }
                }
            }
        }
    }

    // 滑動的選取底色
    Rectangle {
        x: 12
        y: sidebar.markY
        width: sidebar.width - 24
        height: sidebar.markH
        radius: Constants.radius
        color: Constants.thumb
        visible: sidebar.markShown
        Behavior on y {
            NumberAnimation {
                duration: Backend.reduceMotion ? 0 : Constants.travel - 80
                easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
            }
        }
    }

    // 產品名稱:標誌與名字(收起時只留標誌)
    BrandMark {
        id: brandMark
        x: 14
        y: 20
        width: 40
        height: 40
    }
    Txt {
        anchors.left: brandMark.right
        anchors.leftMargin: 10
        anchors.verticalCenter: brandMark.verticalCenter
        opacity: sidebar.open
        visible: opacity > 0.02
        text: Constants.appName.toUpperCase()
        font.family: Constants.numberFamily
        font.pixelSize: Constants.sizeLead + 6
        font.weight: Font.DemiBold
        font.letterSpacing: 4
    }

    // 收起或展開
    Entry {
        id: toggle
        y: 76
        glyph: sidebar.collapsed ? Constants.icoPaneOpen : Constants.icoPaneClose
        text: sidebar.collapsed ? qsTr("展開側邊欄") : qsTr("收起側邊欄")
        onClicked: Backend.setSidebarCollapsed(!sidebar.collapsed)
    }
    Entry {
        id: allProjects
        anchors.top: toggle.bottom
        anchors.topMargin: 10
        key: "projects"
        glyph: Constants.icoAll
        text: qsTr("所有專案")
        trailing: Backend.projects.length > 0 ? Backend.projects.length : ""
        onClicked: Backend.showProjects()
    }
    // 依使用流程:加入專案 → 在專案裡工作 → 跨專案的管制表;說明與設定放在最下面
    Entry {
        id: addEntry
        anchors.top: allProjects.bottom
        anchors.topMargin: 2
        glyph: Constants.icoAdd
        text: qsTr("新增專案")
        onClicked: Backend.addProject()
    }
    Entry {
        id: controlEntry
        anchors.top: addEntry.bottom
        anchors.topMargin: 2
        key: "control"
        glyph: Constants.icoTable
        text: qsTr("專案管制表")
        onClicked: Backend.showControl()
    }

    Txt {
        id: listLabel
        x: 24
        anchors.top: controlEntry.bottom
        anchors.topMargin: 20
        opacity: sidebar.open
        text: qsTr("專案")
        color: Constants.inkFaint
        font.pixelSize: Constants.sizeTiny
        font.weight: Font.Bold
    }
    Rectangle {                                            // 收起時用一條細線代替「專案」兩個字
        x: 20
        anchors.verticalCenter: listLabel.verticalCenter
        width: sidebar.railWidth - 40
        height: 1
        opacity: 1 - sidebar.open
        color: Constants.line
    }

    ListView {
        id: projectList
        anchors.top: listLabel.bottom
        anchors.topMargin: 8
        anchors.bottom: tutorialEntry.top
        anchors.bottomMargin: 8
        x: 12                                          // 清單會把每一列放在 x = 0,所以整個清單往右移,和其他項目對齊
        width: parent.width - 12
        clip: true
        spacing: 2
        boundsBehavior: Flickable.StopAtBounds
        onContentYChanged: sidebar.markShown = sidebar.markShown && !moving
        model: Backend.projects
        delegate: Entry {
            required property var modelData
            key: modelData.rootPath
            text: modelData.name
            // 英數名稱取兩個字(第一個字加下一個大寫字母或數字,沒有就取第二個字);中文取一個字
            initial: {
                var n = modelData.name
                if (n.length === 0)
                    return "?"
                if (n.charCodeAt(0) > 255 || n.length === 1)
                    return n.charAt(0)
                var rest = n.slice(1).match(/[A-Z0-9]/)
                return n.charAt(0).toUpperCase() + (rest ? rest[0] : n.charAt(1).toLowerCase())
            }
            dot: !modelData.scanned ? Constants.inkGhost : Constants.gradeColor(modelData.grade)
            readonly property bool busy: modelData.scanning === true
            trailing: busy ? Math.round(Backend.stagePercent * 100) + "%" : modelData.scanned ? (modelData.grade || "") : ""
            trailingColor: busy ? Constants.primary : modelData.scanned ? Constants.gradeColor(modelData.grade) : Constants.inkMuted
            progress: busy ? Backend.stagePercent : -1
            // 檢測中只有正在檢測的專案可以點(點了回到檢測畫面)
            enabled: Backend.state !== "scanning" || busy
            onClicked: {
                Backend.openProjectSmooth(modelData.rootPath)
                Backend.setSidebarCollapsed(true)          // 選完專案就收起來,把空間讓給內容
            }
        }
    }

    Txt {
        x: 24
        anchors.top: listLabel.bottom
        anchors.topMargin: 14
        width: parent.width - 48
        visible: Backend.projects.length === 0 && sidebar.open > 0.9
        wrapMode: Text.WordWrap
        color: Constants.inkFaint
        font.pixelSize: Constants.sizeSmall
        lineHeight: 1.4
        text: qsTr("還沒有專案。按上面的「新增專案」選一個程式碼資料夾;第一次用的話,先到下面的「教學」打開樣本專案照著做一次。")
    }

    // 說明與設定:教學、知識庫、設定
    Rectangle {
        x: 20
        anchors.bottom: tutorialEntry.top
        anchors.bottomMargin: 6
        width: parent.width - 40
        height: 1
        color: Constants.line
    }
    Entry {
        id: tutorialEntry
        objectName: "tutorialEntry"
        anchors.bottom: knowledgeEntry.top
        anchors.bottomMargin: 2
        key: "tutorial"
        glyph: Constants.icoPlay
        text: qsTr("教學")
        onClicked: Backend.showTutorial()
    }
    Entry {
        id: knowledgeEntry
        anchors.bottom: settingsEntry.top
        anchors.bottomMargin: 2
        key: "knowledge"
        glyph: Constants.icoKnowledge
        text: qsTr("知識庫")
        onClicked: Backend.showKnowledge()
    }
    Entry {
        id: settingsEntry
        anchors.bottom: versionLink.top
        anchors.bottomMargin: 4
        key: "settings"
        glyph: Constants.icoSettings
        text: qsTr("設定")
        onClicked: Backend.setPage("settings")
    }
    // 版本與版次:按一下看每個版次更新了什麼
    AbstractButton {
        id: versionLink
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 10
        x: sidebar.open > 0.5 ? 24 : (sidebar.width - width) / 2
        hoverEnabled: true
        onClicked: { Constants.settingsRequest = "releases"; Backend.setPage("settings") }
        ToolTip.visible: hovered
        ToolTip.delay: 400
        ToolTip.text: qsTr("Argus %1,版次 %2(%3)。按一下看每個版次的更新紀錄").arg(Backend.versionInfo.version)
                      .arg(Backend.versionInfo.build).arg(Backend.versionInfo.date)
        contentItem: Txt {
            text: sidebar.open > 0.5 ? qsTr("Argus %1 · 版次 %2").arg(Backend.versionInfo.version).arg(Backend.versionInfo.build)
                                     : "#" + Backend.versionInfo.build
            font.pixelSize: Constants.sizeTiny
            color: versionLink.hovered ? Constants.primary : Constants.inkFaint
        }
        background: Item {}
    }
}
