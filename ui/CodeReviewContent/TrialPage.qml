import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 測試:隨機抽幾個函式,用工具產生的模擬資料實際執行,看結果對不對。
// 有被檢測出問題的函式,會多一組「問題資料」(例如 SQL 注入字串),用來實際重現那個問題。
// 執行是在專案的暫存副本裡;資料庫、系統指令、網路都換成模擬的,不會動到真正的專案。
// 左邊是抽到的函式,右邊是選到的函式的每一組模擬資料(可以直接改)與執行結果。
Item {
    id: page

    readonly property int side: Constants.side
    readonly property var rows: Backend.trialRows
    readonly property var picked: Backend.trialSelected
    readonly property bool hasPick: picked !== undefined && picked.symbol !== undefined
    property int howMany: 5
    property string from: "all"            // all / issues

    function verdictColor(verdict) {
        return verdict === "reproduced" ? Constants.critical
             : verdict === "error" || verdict === "blocked" || verdict === "timeout" || verdict === "crash" ? Constants.high
             : verdict === "load_error" || verdict === "bad_input" ? Constants.medium
             : verdict === "pass" ? Constants.ok : Constants.inkFaint
    }

    // ---- 上方:抽樣 ----
    Txt {
        id: lead
        x: page.side
        y: 18
        width: parent.width - page.side * 2 - controls.width - 24
        wrapMode: Text.WordWrap
        lineHeight: 1.4
        color: Constants.inkMuted
        maximumLineCount: 2
        elide: Text.ElideRight
        text: Backend.trialPool.loading ? qsTr("正在讀取專案裡的函式(大型專案要幾秒鐘)…")
              : Constants.plural(qsTr("%1 個函式可以直接測,其中 %2 個被檢測出問題。抽幾個出來實際跑一次。")
                  .arg(Backend.trialPool.total).arg(Backend.trialPool.withIssues))
    }
    Txt {
        x: page.side
        y: 74
        width: parent.width - page.side * 2
        elide: Text.ElideRight
        color: Constants.inkFaint
        font.pixelSize: Constants.sizeTiny
        text: qsTr("在專案的暫存副本裡執行;資料庫、系統指令、網路都是模擬的,不會動到真正的專案。目前支援 Python 檔案最上層的函式。")
    }
    Row {
        id: controls
        anchors.right: parent.right
        anchors.rightMargin: page.side
        y: 12
        spacing: 8

        Segmented {
            segmentWidth: 56
            options: [{ "key": "3", "label": qsTr("3 個") }, { "key": "5", "label": qsTr("5 個") },
                      { "key": "10", "label": qsTr("10 個") }]
            value: String(page.howMany)
            onChosen: function (key) { page.howMany = parseInt(key) }
        }
        Segmented {
            segmentWidth: 104
            options: [{ "key": "all", "label": qsTr("所有函式") }, { "key": "issues", "label": qsTr("只抽有問題的") }]
            value: page.from
            onChosen: function (key) { page.from = key }
        }
        ActionButton {
            glyph: Constants.icoRefresh
            primary: true
            implicitHeight: 34
            enabled: !Backend.trialBusy
            text: page.rows.length > 0 ? qsTr("重新抽樣") : qsTr("隨機抽樣")
            onClicked: Backend.sampleTrials(page.howMany, page.from === "issues")
        }
        ActionButton {
            implicitHeight: 34
            glyph: Constants.icoRunTrial
            enabled: page.rows.length > 0 && !Backend.trialBusy
            text: Backend.trialBusy ? qsTr("執行中…") : qsTr("全部執行")
            onClicked: Backend.runAllTrials()
        }
        ActionButton {
            glyph: Constants.icoSave
            implicitHeight: 34
            enabled: page.rows.length > 0 && !Backend.trialBusy
            text: qsTr("存成測試檔")
            onClicked: Backend.exportTrialTests()
        }
        ActionButton {
            implicitHeight: 34
            glyph: Constants.icoExport
            enabled: page.rows.length > 0 && !Backend.trialBusy
            text: qsTr("匯出紀錄")
            onClicked: Backend.exportTrials()
        }
    }

    // ---- 還沒抽樣 ----
    Rectangle {
        visible: page.rows.length === 0
        x: page.side
        y: 104
        width: parent.width - page.side * 2
        height: parent.height - y - page.side
        radius: Constants.cardRadius
        color: Constants.card
        Column {
            anchors.centerIn: parent
            width: 520
            spacing: 14
            Txt {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: qsTr("還沒有抽樣")
                font.pixelSize: Constants.sizeTitle
                font.weight: Font.Bold
            }
            Txt {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                lineHeight: 1.5
                color: Constants.inkMuted
                text: qsTr("按右上角的「隨機抽樣」。工具會替每個抽到的函式準備三組模擬資料(一般資料、空值與零、極端值);函式有被檢測出問題時,再加一組專門用來重現那個問題的資料。也可以從「問題」頁按「用模擬資料測」,直接測某一個問題。")
            }
        }
    }

    // ---- 左:抽到的函式 ----
    Rectangle {
        id: listFrame
        visible: page.rows.length > 0
        x: page.side
        y: 104
        width: 380
        height: parent.height - y - page.side
        radius: Constants.cardRadius
        color: Constants.card
        clip: true

        ListView {
            anchors.fill: parent
            anchors.topMargin: 8
            anchors.bottomMargin: 8
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: page.rows
            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: row.modelData.title !== "" ? row.modelData.title : row.modelData.name + "()"
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, row, null, -1) }
                id: row
                required property var modelData
                readonly property bool current: page.hasPick && page.picked.symbol === modelData.symbol
                width: ListView.view.width
                height: 64
                hoverEnabled: true
                background: Rectangle {
                    color: row.current ? Constants.raised : row.hovered ? Constants.tint(Constants.ink, 0.04) : "transparent"
                    Rectangle { width: 4; height: parent.height; color: page.verdictColor(row.modelData.worst); visible: row.modelData.done > 0 }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Constants.line }
                    Rectangle { anchors.fill: parent; color: "transparent"; border.width: row.visualFocus ? 2 : 0; border.color: Constants.focus }
                }
                contentItem: Item {
                    Txt {
                        x: 18
                        y: 10
                        width: parent.width - 36 - state.width - 8
                        text: row.modelData.title !== "" ? row.modelData.title : row.modelData.name + "()"
                        elide: Text.ElideRight
                        font.family: row.modelData.title !== "" ? Constants.textFamily : Constants.codeFamily
                        font.weight: row.current ? Font.DemiBold : Font.Normal
                    }
                    Txt {
                        x: 18
                        y: 36
                        width: parent.width - 36
                        text: (row.modelData.title !== "" ? row.modelData.name + "()   " : "") + row.modelData.path + ":" + row.modelData.line
                        elide: Text.ElideMiddle
                        color: Constants.inkMuted
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                    }
                    Txt {
                        id: state
                        anchors.right: parent.right
                        anchors.rightMargin: 16
                        y: 11
                        font.pixelSize: Constants.sizeTiny
                        font.weight: Font.DemiBold
                        color: row.modelData.running ? Constants.primary
                             : row.modelData.done > 0 ? page.verdictColor(row.modelData.worst)
                             : row.modelData.issueCount > 0 ? Constants.high : Constants.inkFaint
                        text: row.modelData.running ? qsTr("執行中 %1/%2").arg(row.modelData.done).arg(row.modelData.total)
                            : row.modelData.done > 0 ? row.modelData.worstLabel
                            : row.modelData.issueCount > 0 ? Constants.plural(qsTr("%1 個問題").arg(row.modelData.issueCount)) : qsTr("還沒執行")
                    }
                }
                onClicked: Backend.selectTrial(modelData.symbol)
            }
        }
    }

    // ---- 右:選到的函式、模擬資料與結果 ----
    Rectangle {
        visible: page.rows.length > 0
        anchors.left: listFrame.right
        anchors.leftMargin: Constants.gutter
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: listFrame.top
        anchors.bottom: listFrame.bottom
        radius: Constants.cardRadius
        color: Constants.card
        clip: true

        Flickable {
            id: scroller
            anchors.fill: parent
            anchors.margins: 1
            contentHeight: body.height + 40
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            ScrollBar.vertical: ScrollBar {}

            Column {
                id: body
                x: Constants.pad
                y: 20
                width: scroller.width - Constants.pad * 2
                spacing: 16

                Item {
                    width: parent.width
                    height: 54
                    Txt {
                        width: parent.width - runAll.width - 16
                        text: page.hasPick ? (page.picked.title !== "" ? page.picked.title : page.picked.name + "()") : ""
                        elide: Text.ElideRight
                        font.pixelSize: Constants.sizeTitle
                        font.weight: Font.Bold
                    }
                    Txt {
                        y: 32
                        width: parent.width - runAll.width - 16
                        text: page.hasPick ? page.picked.signature + "    " + page.picked.path + ":" + page.picked.line : ""
                        elide: Text.ElideMiddle
                        color: Constants.inkMuted
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeSmall
                    }
                    ActionButton {
                        id: runAll
                        anchors.right: parent.right
                        glyph: Constants.icoRunTrial
                        enabled: page.hasPick && !Backend.trialBusy
                        text: qsTr("執行這個函式的全部資料")
                        onClicked: Backend.runTrial(page.picked.symbol)
                    }
                }

                // 這個函式被檢測出的問題
                Column {
                    width: parent.width
                    spacing: 4
                    visible: page.hasPick && page.picked.issues.length > 0
                    Txt {
                        text: qsTr("這個函式被檢測出的問題")
                        font.pixelSize: Constants.sizeSmall
                        font.weight: Font.DemiBold
                        color: Constants.primary
                    }
                    Repeater {
                        model: page.hasPick ? page.picked.issues : []
                        delegate: Row {
                            required property var modelData
                            spacing: 10
                            Txt {
                                id: trialLevel
                                width: Math.max(34, implicitWidth)       // 英文的 Critical 比兩個中文字寬
                                text: Constants.tx(modelData.severityLabel)
                                font.pixelSize: Constants.sizeSmall
                                font.weight: Font.Bold
                                color: Constants.severityColor(modelData.severity)
                            }
                            Txt {
                                width: body.width - trialLevel.width - 10
                                wrapMode: Text.WordWrap
                                font.pixelSize: Constants.sizeSmall
                                text: qsTr("%1(第 %2 行)").arg(modelData.title).arg(modelData.line)
                            }
                        }
                    }
                }

                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    lineHeight: 1.4
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    text: qsTr("模擬資料可以直接改再執行。args 是函式的參數;request 裡的 * 代表函式向請求要任何參數都給這個值,也可以寫明參數名稱;@ 開頭的是記號:@auto 依型別自動建立物件(例如設定物件),@file 與 @dir 是測試專用的範例檔案與資料夾,@db 是測試資料庫的連線,@long 是 5000 個字的長字串。")
                }

                // 測試資料庫:依專案的資料表結構建立,函式的查詢真的執行在這些資料上
                Rectangle {
                    id: dbCard
                    property bool open: false
                    width: parent.width
                    height: dbBody.height + 24
                    radius: Constants.radius + 2
                    color: Constants.raised
                    Column {
                        id: dbBody
                        x: 18
                        y: 12
                        width: parent.width - 36
                        spacing: 8
                        Item {
                            width: parent.width
                            height: 30
                            Txt {
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - dbToggle.width - 12
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeSmall
                                color: Constants.inkMuted
                                text: Backend.trialDatabase.length > 0
                                      ? Constants.plural(qsTr("測試資料庫:依專案的資料表結構建了 %1 張表,每張 3 筆資料。函式的查詢是真的執行在這些資料上,每次執行都重建。")
                                            .arg(Backend.trialDatabase.length))
                                      : qsTr("這個專案沒有找到資料表結構,資料庫查詢會回傳一筆固定的假資料。")
                            }
                            ActionButton {
                                id: dbToggle
                                glyph: dbCard.open ? Constants.icoChevronUp : Constants.icoChevronDown
                                anchors.right: parent.right
                                implicitHeight: 30
                                visible: Backend.trialDatabase.length > 0
                                text: dbCard.open ? qsTr("收起資料") : qsTr("看資料")
                                onClicked: dbCard.open = !dbCard.open
                            }
                        }
                        Repeater {
                            model: dbCard.open ? Backend.trialDatabase : []
                            delegate: Column {
                                required property var modelData
                                width: dbBody.width
                                spacing: 2
                                Txt {
                                    width: parent.width
                                    wrapMode: Text.WrapAnywhere
                                    font.family: Constants.codeFamily
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                    text: modelData.name + "(" + modelData.columns + ")"
                                }
                                Repeater {
                                    model: modelData.rows
                                    delegate: Text {
                                        required property string modelData
                                        width: dbBody.width
                                        text: modelData
                                        textFormat: Text.PlainText
                                        wrapMode: Text.WrapAnywhere
                                        font.family: Constants.codeFamily
                                        font.pixelSize: 12
                                        color: Constants.codeInk
                                    }
                                }
                            }
                        }
                    }
                }

                // 每一組模擬資料
                Repeater {
                    model: page.hasPick ? page.picked.cases : []
                    delegate: Rectangle {
                        id: caseCard
                        required property var modelData
                        readonly property bool done: modelData.state === "done"
                        readonly property bool waiting: modelData.state === "running" || modelData.state === "queued"

                        width: body.width
                        height: caseBody.height + 32
                        radius: Constants.radius + 2
                        color: Constants.raised

                        Rectangle {
                            visible: caseCard.done
                            width: 4
                            height: parent.height
                            radius: 2
                            color: page.verdictColor(caseCard.modelData.verdict)
                        }

                        Column {
                            id: caseBody
                            x: 18
                            y: 16
                            width: parent.width - 36
                            spacing: 10

                            Item {
                                width: parent.width
                                height: 32
                                Txt {
                                    id: caseName
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: caseCard.modelData.label
                                    font.pixelSize: Constants.sizeLead
                                    font.weight: Font.Bold
                                    color: caseCard.modelData.kind === "attack" ? Constants.high : Constants.ink
                                }
                                Row {
                                    anchors.right: parent.right
                                    spacing: 8
                                    ActionButton {
                                        glyph: Constants.icoReset
                                        implicitHeight: 30
                                        visible: editor.text !== caseCard.modelData.original
                                        enabled: !Backend.trialBusy
                                        text: qsTr("還原")
                                        onClicked: Backend.resetTrialInput(page.picked.symbol, caseCard.modelData.id)
                                    }
                                    ActionButton {
                                        implicitHeight: 30
                                        glyph: Constants.icoRunTrial
                                        enabled: !Backend.trialBusy
                                        text: caseCard.waiting ? qsTr("執行中…") : caseCard.done ? qsTr("再執行一次") : qsTr("執行")
                                        onClicked: Backend.runTrialCase(page.picked.symbol, caseCard.modelData.id, editor.text)
                                    }
                                }
                            }
                            Txt {
                                width: parent.width
                                wrapMode: Text.WordWrap
                                lineHeight: 1.4
                                color: Constants.inkMuted
                                font.pixelSize: Constants.sizeSmall
                                text: caseCard.modelData.why
                            }

                            // 模擬資料:可以直接改
                            Rectangle {
                                width: parent.width
                                height: Math.min(260, editor.implicitHeight + 4)
                                radius: Constants.radius
                                color: Constants.codeBg
                                border.width: editor.activeFocus ? 2 : 0
                                border.color: Constants.focus
                                clip: true
                                Flickable {
                                    id: editorScroll
                                    anchors.fill: parent
                                    contentHeight: editor.implicitHeight
                                    boundsBehavior: Flickable.StopAtBounds
                                    clip: true
                                    ScrollBar.vertical: ScrollBar {}
                                    TextArea.flickable: TextArea {
                                        id: editor
                                        text: caseCard.modelData.input
                                        wrapMode: TextEdit.WrapAnywhere
                                        textFormat: TextEdit.PlainText
                                        selectByMouse: true
                                        font.family: Constants.codeFamily
                                        font.pixelSize: 13
                                        color: Constants.codeInk
                                        selectionColor: Constants.primary
                                        selectedTextColor: Constants.primaryText
                                        leftPadding: 12
                                        rightPadding: 12
                                        topPadding: 10
                                        bottomPadding: 10
                                        background: null
                                        onEditingFinished: Backend.setTrialInput(page.picked.symbol, caseCard.modelData.id, text)
                                    }
                                }
                            }

                            // 結果
                            Column {
                                width: parent.width
                                spacing: 8
                                visible: caseCard.done

                                Row {
                                    spacing: 10
                                    Rectangle {
                                        width: verdictText.implicitWidth + 18
                                        height: 24
                                        radius: 12
                                        color: Constants.tint(page.verdictColor(caseCard.modelData.verdict), 0.2)
                                        Txt {
                                            id: verdictText
                                            anchors.centerIn: parent
                                            text: Constants.tx(caseCard.modelData.verdictLabel)
                                            font.pixelSize: Constants.sizeSmall
                                            font.weight: Font.Bold
                                            color: page.verdictColor(caseCard.modelData.verdict)
                                        }
                                    }
                                    Txt {
                                        anchors.verticalCenter: parent.verticalCenter
                                        visible: caseCard.modelData.seconds > 0
                                        color: Constants.inkFaint
                                        font.pixelSize: Constants.sizeTiny
                                        text: qsTr("%1 秒").arg(caseCard.modelData.seconds.toFixed(2))
                                    }
                                }
                                Txt {
                                    width: parent.width
                                    wrapMode: Text.WordWrap
                                    lineHeight: 1.4
                                    text: caseCard.modelData.summary
                                }
                                Repeater {
                                    model: [
                                        { "label": qsTr("回傳值"), "text": caseCard.modelData.returned },
                                        { "label": qsTr("例外的位置"), "text": caseCard.modelData.trace },
                                        { "label": qsTr("印出的文字"), "text": caseCard.modelData.stdout },
                                        { "label": qsTr("函式向請求要了這些參數"), "text": caseCard.modelData.asked },
                                        { "label": qsTr("沒有安裝、用替身取代的套件"), "text": caseCard.modelData.stubs || "" }
                                    ]
                                    delegate: Column {
                                        required property var modelData
                                        width: caseBody.width
                                        spacing: 3
                                        visible: (modelData.text || "") !== ""
                                        Txt { text: modelData.label; color: Constants.inkFaint; font.pixelSize: Constants.sizeTiny }
                                        Text {
                                            width: parent.width
                                            text: (modelData.text || "").trim()
                                            textFormat: Text.PlainText
                                            wrapMode: Text.WrapAnywhere
                                            maximumLineCount: 14
                                            elide: Text.ElideRight
                                            font.family: Constants.codeFamily
                                            font.pixelSize: 12
                                            color: Constants.codeInk
                                        }
                                    }
                                }
                                // 函式做了哪些會動到外部的事(都是模擬的,沒有真的執行)
                                Column {
                                    width: parent.width
                                    spacing: 3
                                    visible: caseCard.modelData.ops.length > 0
                                    Txt {
                                        text: qsTr("函式做了這些事(都被模擬環境攔下,沒有真的執行)")
                                        color: Constants.inkFaint
                                        font.pixelSize: Constants.sizeTiny
                                    }
                                    Repeater {
                                        model: caseCard.modelData.ops
                                        delegate: Row {
                                            required property var modelData
                                            spacing: 10
                                            Txt {
                                                width: 96
                                                text: Constants.tx(modelData.kindLabel)
                                                font.pixelSize: Constants.sizeTiny
                                                font.weight: modelData.flagged ? Font.Bold : Font.Normal
                                                color: modelData.flagged ? Constants.critical : Constants.inkMuted
                                            }
                                            Text {
                                                width: caseBody.width - 106
                                                text: modelData.text
                                                textFormat: Text.PlainText
                                                wrapMode: Text.WrapAnywhere
                                                maximumLineCount: 4
                                                elide: Text.ElideRight
                                                font.family: Constants.codeFamily
                                                font.pixelSize: 12
                                                color: modelData.flagged ? Constants.critical : Constants.codeInk
                                            }
                                        }
                                    }
                                    Txt {
                                        visible: (caseCard.modelData.opsHidden || 0) > 0
                                        color: Constants.inkFaint
                                        font.pixelSize: Constants.sizeTiny
                                        text: qsTr("還有 %1 筆沒有列出。").arg(caseCard.modelData.opsHidden || 0)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    LoadingVeil {
        busy: Backend.trialPool.loading === true
        expected: 4
        text: qsTr("正在讀取專案裡的函式…")
    }
}
