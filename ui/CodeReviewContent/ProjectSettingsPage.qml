import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 專案設定:這個專案自己的名稱、預設檢測方式、要排除的資料夾,以及移除專案。
Flickable {
    id: page

    readonly property int column: Math.min(760, width - Constants.side * 2)
    property string chosenMode: Backend.projectDefaultMode

    contentWidth: width
    contentHeight: dangerCard.y + dangerCard.height + Constants.side
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    ScrollBar.vertical: ScrollBar {}

    Connections {
        target: Backend
        function onChanged() {
            if (!nameField.activeFocus && nameField.text !== Backend.projectName)
                nameField.text = Backend.projectName
            if (!excludeField.activeFocus && excludeField.text !== Backend.projectExcludes)
                excludeField.text = Backend.projectExcludes
            page.chosenMode = Backend.projectDefaultMode
        }
    }

    Card {
        id: mainCard
        x: Constants.side
        y: 20
        width: page.column
        height: form.height + 132
        title: qsTr("這個專案的設定")

        Column {
            id: form
            width: parent.width
            spacing: 20

            Column {
                width: parent.width
                spacing: 6
                Txt { text: qsTr("顯示的名稱"); font.weight: Font.Bold }
                Field { id: nameField; width: 360; text: Backend.projectName }
                Txt {
                    text: qsTr("只改這個工具裡顯示的名稱,不會改資料夾。")
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                }
            }

            Column {
                width: parent.width
                spacing: 6
                Txt { text: qsTr("資料夾"); font.weight: Font.Bold }
                Txt {
                    width: parent.width
                    text: Backend.projectPath
                    elide: Text.ElideMiddle
                    color: Constants.inkMuted
                    font.family: Constants.codeFamily
                    font.pixelSize: Constants.sizeSmall
                }
            }

            Column {
                width: parent.width
                spacing: 8
                Txt { text: qsTr("預設的檢測方式"); font.weight: Font.Bold }
                Rectangle {
                    id: modeSwitch
                    width: 480
                    height: 36
                    radius: Constants.radius
                    color: Constants.track
                    readonly property var keys: ["quick", "dynamic", "standard", "deep", "full"]
                    readonly property real segment: (width - 6) / 5
                    Rectangle {
                        x: 3 + Math.max(0, modeSwitch.keys.indexOf(page.chosenMode)) * modeSwitch.segment
                        y: 3
                        width: modeSwitch.segment
                        height: parent.height - 6
                        radius: Constants.radius - 2
                        color: Constants.thumb
                        Behavior on x {
                            NumberAnimation {
                                duration: Backend.reduceMotion ? 0 : Constants.travel - 80
                                easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
                            }
                        }
                    }
                    Repeater {
                        model: [qsTr("快速"), qsTr("實測"), qsTr("標準"), qsTr("深度"), qsTr("完整")]
                        delegate: AbstractButton {
                            Accessible.role: Accessible.RadioButton
                            Accessible.name: segment.modelData
                            id: segment
                            required property string modelData
                            required property int index
                            x: 3 + index * modeSwitch.segment
                            width: modeSwitch.segment
                            height: modeSwitch.height
                            contentItem: Txt {
                                text: segment.modelData
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                font.weight: page.chosenMode === modeSwitch.keys[segment.index] ? Font.Bold : Font.Normal
                                color: page.chosenMode === modeSwitch.keys[segment.index] ? Constants.ink : Constants.inkMuted
                            }
                            background: Rectangle {
                                color: "transparent"
                                radius: Constants.radius
                                border.width: segment.visualFocus ? 2 : 0
                                border.color: Constants.focus
                            }
                            onClicked: page.chosenMode = modeSwitch.keys[index]
                        }
                    }
                }
                Txt {
                    text: qsTr("按「開始檢測」時先選到這一種;每次開始前仍然可以改。")
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                }
            }

            // 第 24 代:專案資料夾裡的 .argus.toml(團隊共用、跟著程式碼進版本控制;這裡只顯示,不改它)
            Column {
                width: parent.width
                spacing: 4
                visible: Backend.projectFile.found === true
                Txt { text: qsTr("專案裡的 .argus.toml(團隊共用的設定,和這一頁的設定合併)"); font.weight: Font.Bold }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkMuted
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("排除 %1 個資料夾、停用 %2 條規則、調整 %3 條規則的嚴重度。改這些要改專案裡的檔案(和程式碼一起提交),這裡不會改它。")
                          .arg((Backend.projectFile.exclude || []).length).arg((Backend.projectFile.disable || []).length)
                          .arg((Backend.projectFile.severity || []).length)
                }
                Repeater {
                    model: (Backend.projectFile.disable || []).concat(Backend.projectFile.severity || []).slice(0, 12)
                    delegate: Txt {
                        required property string modelData
                        width: parent.width
                        elide: Text.ElideRight
                        font.pixelSize: Constants.sizeTiny
                        color: Constants.inkMuted
                        text: "· " + modelData
                    }
                }
                Repeater {
                    model: Backend.projectFile.problems || []
                    delegate: Txt {
                        required property string modelData
                        width: parent.width
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeTiny
                        color: Constants.high
                        text: "! " + modelData
                    }
                }
            }

            Column {
                width: parent.width
                spacing: 6
                Txt { text: qsTr("不要檢測的資料夾"); font.weight: Font.Bold }
                Field {
                    id: excludeField
                    width: parent.width
                    text: Backend.projectExcludes
                    placeholderText: qsTr("例如:tests、migrations、src/generated")
                }
                Txt {
                    // 沒有排除任何資料夾:說清楚目前的範圍
                    visible: excludeField.text.trim() === ""
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkMuted
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("目前沒有排除任何資料夾:整個專案都會檢測。")
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: qsTr("用頓號或逗號分開。只寫名稱會排除所有同名的資料夾;寫相對路徑只排除那一個。.git、node_modules、虛擬環境這些本來就不會檢測。")
                }
            }
        }

        ActionButton {
            glyph: Constants.icoSave
            anchors.bottom: parent.bottom
            primary: true
            text: qsTr("儲存專案設定")
            onClicked: Backend.saveProjectSettings(nameField.text, page.chosenMode, excludeField.text)
        }
    }

    Card {
        id: trustCard
        x: Constants.side
        anchors.top: mainCard.bottom
        anchors.topMargin: Constants.gutter
        width: page.column
        height: trustForm.height + 320
        title: qsTr("品質門檻、外送限制與測試")

        property string failOn: Backend.gatePolicy.fail_on
        property string tiers: Backend.gatePolicy.tiers

        Connections {
            target: Backend
            function onChanged() {
                if (!scoreField.activeFocus && !aiExcludeField.activeFocus) {
                    trustCard.failOn = Backend.gatePolicy.fail_on
                    trustCard.tiers = Backend.gatePolicy.tiers
                }
                if (!aiExcludeField.activeFocus && aiExcludeField.text !== Backend.aiExcludes)
                    aiExcludeField.text = Backend.aiExcludes
            }
        }

        Column {
            id: trustForm
            width: parent.width
            spacing: 20

            Column {
                width: parent.width
                spacing: 8
                Txt { text: qsTr("什麼情況算不通過"); font.weight: Font.Bold }
                Segmented {
                    segmentWidth: 190
                    value: trustCard.failOn
                    options: [
                        { "key": "new_critical", "label": qsTr("新增了嚴重問題") },
                        { "key": "new_high", "label": qsTr("新增了嚴重或高風險") },
                        { "key": "any_critical", "label": qsTr("還有任何嚴重問題") }
                    ]
                    onChosen: function (key) { trustCard.failOn = key }
                }
            }
            Column {
                width: parent.width
                spacing: 6
                Txt { text: qsTr("最低健康分數"); font.weight: Font.Bold }
                Field {
                    id: scoreField
                    width: 200
                    text: Backend.gatePolicy.min_score > 0 ? Backend.gatePolicy.min_score : ""
                    placeholderText: qsTr("留空表示不看分數")
                    validator: DoubleValidator { bottom: 0; top: 100; decimals: 1; notation: DoubleValidator.StandardNotation }
                }
            }
            Column {
                width: parent.width
                spacing: 8
                Txt { text: qsTr("哪些問題計入分數與門檻"); font.weight: Font.Bold }
                Segmented {
                    segmentWidth: 190
                    value: trustCard.tiers
                    options: [
                        { "key": "all", "label": qsTr("所有問題") },
                        { "key": "solid", "label": qsTr("只算已確認與很可能") }
                    ]
                    onChosen: function (key) { trustCard.tiers = key }
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: qsTr("目前的規則:%1 每次檢測都會把當時的規則寫進結果與稽核紀錄。").arg(Backend.gatePolicy.text)
                }
            }
            Column {
                width: parent.width
                spacing: 6
                Txt { text: qsTr("不送給 AI 的路徑"); font.weight: Font.Bold }
                Field {
                    id: aiExcludeField
                    width: parent.width
                    text: Backend.aiExcludes
                    placeholderText: qsTr("例如:config、src/billing、*.env、secrets/*.py")
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: qsTr("用頓號或逗號分開,可以寫資料夾、檔案或萬用字元。這些檔案仍然會被規則檢查,只是內容不會送給 AI。")
                }
            }
            Column {
                width: parent.width
                spacing: 6
                Txt { text: qsTr("這個專案自己的規則"); font.weight: Font.Bold }
                Rectangle {
                    width: parent.width
                    height: 110
                    radius: Constants.radius
                    color: Constants.raised
                    border.width: customRules.activeFocus ? 2 : 0
                    border.color: Constants.focus
                    ScrollView {
                        anchors.fill: parent
                        anchors.margins: 4
                        TextArea {
                            id: customRules
                            text: Backend.customRulesText
                            placeholderText: qsTr("每行一條:代號 | 嚴重度 | 正規表示式 | 說明\n例如:NO-PRINT | 低 | %1 | 正式的程式不要用 print,改用 logging").arg("\\bprint\\(")
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeSmall
                            color: Constants.ink
                            placeholderTextColor: Constants.inkFaint
                            selectByMouse: true
                            wrapMode: TextEdit.NoWrap
                            background: null
                        }
                    }
                }
                Row {
                    spacing: 12
                    ActionButton {
                        glyph: Constants.icoSave
                        implicitHeight: 32
                        text: qsTr("儲存自訂規則")
                        onClicked: customProblem.text = Backend.saveCustomRules(customRules.text)
                    }
                    Txt {
                        id: customProblem
                        anchors.verticalCenter: parent.verticalCenter
                        color: Constants.high
                        font.pixelSize: Constants.sizeTiny
                    }
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: qsTr("嚴重度寫 嚴重、高、中、低。規則會一行一行比對每個程式檔,找到的列為「需要人看」。某一行是例外時,在那一行後面寫註解略過:# argus: ignore[規則代號] 理由。內建的規則也可以這樣略過;沒有寫理由的不會生效。")
                }
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                color: Constants.inkFaint
                font.pixelSize: Constants.sizeTiny
                lineHeight: 1.4
                text: qsTr("條件寫反、少算一筆這類邏輯錯誤,規則看不出來。兩個辦法都是實際執行程式,而且都在副本上做,原本的專案不會被更動。行為基準(預設開啟):在隔離的環境裡呼叫每個函式,資料庫、網路、系統指令都換成記錄器。專案自己的測試(預設關閉):測試行程不能連到這台電腦以外的地方,也不能寫到副本以外的位置;自訂的測試指令(例如 npm test)沒有這層防護。")
            }
        }

        SharpCheck {
            id: behaviourBox
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 178
            checked: Backend.behaviourOn
            height: 34
            palette.windowText: Constants.ink
            font.family: Constants.textFamily
            font.pixelSize: Constants.sizeBody
            text: qsTr("檢測時比對行為基準(用固定的模擬資料在副本上執行每個函式,結果和以前不同就報)")
            onToggled: Backend.setBehaviourCheck(checked)
        }
        Row {
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 96
            spacing: 12
            Column {
                spacing: 4
                Txt { text: qsTr("測試指令"); font.pixelSize: Constants.sizeSmall; color: Constants.inkMuted }
                Field {
                    id: testCommandField
                    width: 250
                    text: Backend.testCommand
                    placeholderText: qsTr("留空:用 pytest")
                }
            }
            Column {
                spacing: 4
                Txt { text: qsTr("執行測試用的 Python"); font.pixelSize: Constants.sizeSmall; color: Constants.inkMuted }
                Field {
                    id: testPythonField
                    width: 330
                    text: Backend.testPython
                    placeholderText: qsTr("留空:用這套工具的;或填專案 .venv 裡的 python.exe")
                }
            }
            ActionButton {
                glyph: Constants.icoSave
                anchors.bottom: parent.bottom
                text: qsTr("儲存測試設定")
                onClicked: Backend.saveTestSettings(testCommandField.text, testPythonField.text)
            }
        }

        SharpCheck {
            id: runTestsBox
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 56
            checked: Backend.runTests
            height: 34
            palette.windowText: Constants.ink
            font.family: Constants.textFamily
            font.pixelSize: Constants.sizeBody
            text: qsTr("檢測時在副本上執行專案自己的測試(pytest)")
            onToggled: Backend.setRunTests(checked)
        }

        ActionButton {
            glyph: Constants.icoSave
            anchors.bottom: parent.bottom
            primary: true
            text: qsTr("儲存門檻與限制")
            onClicked: Backend.saveTrustSettings(trustCard.failOn, scoreField.text, trustCard.tiers, aiExcludeField.text)
        }
        // 信任這個專案:實測模式、測試頁、功能地圖的介面會執行它的程式(第一次會問;這裡可以取消)
        ActionButton {
            glyph: Constants.icoShield
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            text: Backend.projectTrusted ? qsTr("已信任這個專案(按一下取消信任)") : qsTr("還沒信任:執行專案的程式前會先問")
            enabled: Backend.projectTrusted
            onClicked: Backend.revokeTrust()
        }
    }

    // 定時檢測:程式開著、而且打開這個專案時,每天固定時間做一次快速檢測(不用 AI、不花錢、不執行專案的程式)
    Card {
        id: scheduleCard
        x: Constants.side
        anchors.top: trustCard.bottom
        anchors.topMargin: Constants.gutter
        width: page.column
        height: scheduleColumn.height + 96
        title: qsTr("定時與自動檢測")
        note: Backend.schedule.last !== "" ? qsTr("上一次:%1").arg(Backend.schedule.last) : ""

        Column {
            id: scheduleColumn
            width: parent.width
            spacing: 12
            Row {
                spacing: 14
                SharpCheck {
                    id: scheduleBox
                    anchors.verticalCenter: parent.verticalCenter
                    checked: Backend.schedule.enabled
                    height: 34
                    palette.windowText: Constants.ink
                    font.family: Constants.textFamily
                    font.pixelSize: Constants.sizeBody
                    text: qsTr("每天在這個時間做一次快速檢測")
                }
                Field {
                    id: scheduleTime
                    anchors.verticalCenter: parent.verticalCenter
                    width: 96
                    text: Backend.schedule.time
                    placeholderText: "09:00"
                    Accessible.name: qsTr("定時檢測的時間")
                }
                ActionButton {
                    anchors.verticalCenter: parent.verticalCenter
                    glyph: Constants.icoSave
                    text: qsTr("儲存")
                    onClicked: scheduleProblem.text = Backend.setSchedule(scheduleBox.checked, scheduleTime.text)
                }
            }
            Txt {
                id: scheduleProblem
                visible: text !== ""
                color: Constants.high
                font.pixelSize: Constants.sizeSmall
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                color: Constants.inkFaint
                font.pixelSize: Constants.sizeTiny
                lineHeight: 1.4
                text: qsTr("只在程式開著、而且打開這個專案時執行;錯過的時間不補做,隔天照常。只做快速檢測:不用 AI、不花錢,也不執行專案的程式。不會更動 Windows 的排程或開機設定。")
            }
            // 檔案改了自動檢測(第 4 代的突變,第 25 代轉正;預設關閉)
            SharpCheck {
                objectName: "autoScan"
                checked: Backend.autoScan
                text: qsTr("檔案改了自動做快速檢測:改完停兩分鐘沒再動,就檢測一次(不用 AI、不花錢)")
                onToggled: Backend.setAutoScan(checked)
            }
            // git 歷史裡刪掉的金鑰(第 18 代的突變,第 25 代轉正):每個專案可以關
            SharpCheck {
                objectName: "historySecrets"
                checked: Backend.historySecrets
                text: qsTr("全專案檢測時,也找 git 歷史裡已經刪掉、但還查得到的金鑰(最近 500 個提交,唯讀;預設開啟)")
                onToggled: Backend.setHistorySecrets(checked)
            }
        }
    }

    Card {
        id: dangerCard
        x: Constants.side
        anchors.top: scheduleCard.bottom
        anchors.topMargin: Constants.gutter
        width: page.column
        height: 132
        title: qsTr("移除這個專案")

        Txt {
            width: parent.width - removeButton.width - 24
            wrapMode: Text.WordWrap
            color: Constants.inkMuted
            lineHeight: 1.45
            text: Constants.plural(qsTr("會刪除它在這個工具裡的 %1 次檢測紀錄和所有標記,刪除後無法復原。專案資料夾裡的檔案不會被更動。")
                      .arg(Backend.projectScanCount))
        }
        ActionButton {
            id: removeButton
            anchors.right: parent.right
            danger: true
            glyph: Constants.icoDelete
            text: qsTr("移除專案")
            onClicked: confirm.open()
        }
    }

    Popup {
        id: confirm
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 460
        modal: true
        focus: true
        padding: 28
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: Constants.scrim }
        background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }
        enter: Transition {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Backend.reduceMotion ? 0 : Constants.quick }
        }
        exit: Transition {
            NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Backend.reduceMotion ? 0 : 110 }
        }
        contentItem: Column {
            spacing: 14
            Txt {
                width: parent.width
                text: qsTr("移除專案 %1?").arg(Backend.projectName)
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeTitle
                font.weight: Font.Bold
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                color: Constants.inkMuted
                lineHeight: 1.45
                text: Constants.plural(qsTr("%1 次檢測紀錄和所有標記會被刪除,無法復原。").arg(Backend.projectScanCount))
            }
            Row {
                anchors.right: parent.right
                spacing: 10
                ActionButton { glyph: Constants.icoCancel; text: qsTr("取消"); onClicked: confirm.close() }
                ActionButton {
                    glyph: Constants.icoDelete
                    primary: true
                    danger: true
                    text: qsTr("移除專案")
                    onClicked: { confirm.close(); Backend.removeProject(Backend.projectPath) }
                }
            }
        }
    }
}
