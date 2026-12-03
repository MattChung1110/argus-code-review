import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 問答:針對這次檢測的結果向 AI 提問。回答只根據檢測資料,並附上程式位置。
Item {
    id: page

    readonly property int side: Constants.side
    readonly property int column: Math.min(920, width - side * 2)

    function send() {
        if (input.text.trim().length === 0 || Backend.asking)
            return
        Backend.askQuestion(input.text)
        input.clear()
    }

    Txt {
        id: title
        x: page.side
        y: 20
        font.pixelSize: Constants.sizeSmall
        muted: true
        text: qsTr("AI 只根據這次檢測的問題清單、模組依賴和資料表回答,不會讀取整份原始碼。")
    }

    // AI 還不能用時,一打開就說原因與下一步(第 2 代);不用等按下去才看到錯誤
    Rectangle {
        id: readyNote
        objectName: "askReadyNote"
        x: page.side
        anchors.top: title.bottom
        anchors.topMargin: visible ? 14 : 0
        width: page.column
        visible: Backend.askReady.length > 0
        height: visible ? readyText.implicitHeight + 24 : 0
        radius: Constants.radius
        color: Constants.card
        border.width: 1
        border.color: Constants.medium
        Txt {
            id: readyText
            x: 14
            width: parent.width - 28
            anchors.verticalCenter: parent.verticalCenter
            wrapMode: Text.WordWrap
            text: Backend.askReady
        }
    }

    Field {
        id: input
        x: page.side
        anchors.top: readyNote.bottom
        anchors.topMargin: 16
        width: page.column - sendButton.width - 10
        implicitHeight: 44
        background: Rectangle {
            radius: Constants.radius
            color: Constants.card
            border.width: input.activeFocus ? 2 : 1
            border.color: input.activeFocus ? Constants.focus : Constants.line
        }
        enabled: !Backend.asking
        placeholderText: qsTr("例如:哪些地方有 SQL 注入的風險?")
        onAccepted: page.send()
    }
    ActionButton {
        id: sendButton
        anchors.left: input.right
        anchors.leftMargin: 10
        anchors.verticalCenter: input.verticalCenter
        implicitHeight: 44
        primary: true
        glyph: Constants.icoSend
        text: Backend.asking ? qsTr("回答中…") : qsTr("提問")
        enabled: !Backend.asking && input.text.trim().length > 0
        onClicked: page.send()
    }

    // 依這次檢測建議要問的問題(附依據;按一下就問)。還沒問過時列在輸入框下面;問過之後縮成一列在回答上面
    Column {
        id: suggestions
        x: page.side
        anchors.top: input.bottom
        anchors.topMargin: 22
        width: page.column
        spacing: 8
        visible: Backend.answers.length === 0

        Txt { text: qsTr("還沒有問過問題。依這次檢測,建議你問:"); muted: true; font.pixelSize: Constants.sizeSmall }
        Repeater {
            model: Backend.askSuggestions
            delegate: AbstractButton {
                Accessible.role: Accessible.Button
                Accessible.name: example.modelData.question
                id: example
                required property var modelData
                width: page.column
                height: 58
                hoverEnabled: true
                enabled: !Backend.asking
                background: Rectangle {
                    radius: Constants.radius
                    color: example.hovered ? Constants.hover : Constants.card
                    border.width: example.visualFocus ? 2 : 1
                    border.color: example.visualFocus ? Constants.focus : Constants.line
                }
                contentItem: Item {
                    Txt {
                        x: 14
                        y: 9
                        width: parent.width - 28
                        elide: Text.ElideRight
                        text: example.modelData.question
                    }
                    Txt {
                        x: 14
                        y: 33
                        width: parent.width - 28
                        elide: Text.ElideRight
                        muted: true
                        font.pixelSize: Constants.sizeTiny
                        text: example.modelData.kind === "scan" ? qsTr("依據:%1").arg(example.modelData.basis) : qsTr("通用的問題")
                    }
                }
                onClicked: Backend.askQuestion(modelData.question)
            }
        }
        // 存起來的問答筆記(第 5 代)
        Txt {
            visible: Backend.answerNotes.length > 0
            topPadding: 14
            text: qsTr("存起來的筆記(%1 則)").arg(Backend.answerNotes.length)
            muted: true
            font.pixelSize: Constants.sizeSmall
        }
        Repeater {
            model: Backend.answerNotes.slice(0, 8)
            delegate: Item {
                id: noteRow
                required property var modelData
                width: page.column
                height: 52
                Txt { x: 4; y: 4; width: parent.width - 130; elide: Text.ElideRight; text: noteRow.modelData.question }
                Txt { x: 4; y: 26; width: parent.width - 130; elide: Text.ElideRight; muted: true; font.pixelSize: Constants.sizeTiny
                      text: noteRow.modelData.at + "  " + noteRow.modelData.answer }
                ActionButton {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    implicitHeight: 30
                    primary: false
                    glyph: Constants.icoDelete
                    text: qsTr("刪掉")
                    onClicked: Backend.deleteAnswerNote(noteRow.modelData.question)
                }
            }
        }
    }
    Flow {
        id: moreQuestions
        x: page.side
        anchors.top: input.bottom
        anchors.topMargin: 14
        width: page.column
        spacing: 8
        visible: Backend.answers.length > 0 && Backend.askSuggestions.length > 0
        Txt { text: qsTr("還可以問:"); muted: true; font.pixelSize: Constants.sizeSmall; height: 30; verticalAlignment: Text.AlignVCenter }
        Repeater {
            model: Backend.askSuggestions.filter(function (s) {
                return !Backend.answers.some(function (a) { return a.question === s.question })
            }).slice(0, 3)
            delegate: ActionButton {
                required property var modelData
                implicitHeight: 30
                font.pixelSize: Constants.sizeSmall
                font.weight: Font.Normal
                glyph: Constants.icoChat
                text: modelData.question.length > 34 ? modelData.question.slice(0, 33) + "…" : modelData.question
                enabled: !Backend.asking
                ToolTip.visible: hovered
                ToolTip.text: modelData.question + (modelData.kind === "scan" ? "\n" + qsTr("依據:%1").arg(modelData.basis) : "")
                onClicked: Backend.askQuestion(modelData.question)
            }
        }
    }

    ListView {
        x: page.side
        anchors.top: moreQuestions.visible ? moreQuestions.bottom : input.bottom
        anchors.topMargin: 18
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: page.column
        clip: true
        spacing: 14
        visible: Backend.answers.length > 0
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        model: Backend.answers

        delegate: Rectangle {
            id: entry
            required property var modelData
            required property int index
            width: ListView.view.width
            height: content.height + 36
            radius: Constants.cardRadius
            color: Constants.card

            Column {
                id: content
                x: 20
                y: 18
                width: parent.width - 40
                spacing: 10

                Txt {
                    width: parent.width
                    text: entry.modelData.question
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeLead
                    font.weight: Font.DemiBold
                }
                Txt {
                    visible: entry.modelData.pending
                    text: qsTr("AI 正在看檢測資料…")
                    muted: true
                }
                Txt {
                    visible: entry.modelData.error !== ""
                    width: parent.width
                    wrapMode: Text.WrapAnywhere
                    color: Constants.critical
                    text: qsTr("沒有拿到回答:%1\n請到「設定」確認 AI 可以使用。").arg(entry.modelData.error)
                }
                Txt {
                    visible: entry.modelData.answer !== ""
                    width: parent.width
                    text: entry.modelData.answer
                    wrapMode: Text.WordWrap
                    lineHeight: 1.5
                }
                Flow {
                    width: parent.width
                    spacing: 8
                    visible: entry.modelData.references.length > 0
                    Repeater {
                        model: entry.modelData.references
                        delegate: AbstractButton {
                            id: reference
                            required property var modelData
                            implicitHeight: 30
                            leftPadding: 10
                            rightPadding: 10
                            hoverEnabled: true
                            ToolTip.visible: hovered && modelData.note !== ""
                            ToolTip.text: modelData.note
                            contentItem: Txt {
                                text: reference.modelData.file + ":" + reference.modelData.line
                                verticalAlignment: Text.AlignVCenter
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeTiny
                                color: Constants.primary
                            }
                            background: Rectangle {
                                radius: 15
                                color: reference.hovered ? Constants.hover : Constants.raised
                                border.width: reference.visualFocus ? 2 : 1
                                border.color: reference.visualFocus ? Constants.focus : Constants.line
                            }
                            onClicked: Backend.showFile(modelData.file)
                        }
                    }
                }
                // 這個回答對不對:累積成這個專案 AI 問答的準確度(記進稽核紀錄;再按一次取消)
                Row {
                    spacing: 8
                    visible: !entry.modelData.pending && entry.modelData.error === "" && entry.modelData.answer !== ""
                    Repeater {
                        model: [{ "key": "useful", "label": qsTr("有用"), "glyph": Constants.icoCheck },
                                { "key": "wrong", "label": qsTr("答錯了"), "glyph": Constants.icoWarning }]
                        delegate: ActionButton {
                            required property var modelData
                            readonly property bool chosen: entry.modelData.rating === modelData.key
                            implicitHeight: 30
                            glyph: modelData.glyph
                            text: modelData.label
                            primary: chosen
                            danger: chosen && modelData.key === "wrong"
                            Accessible.name: qsTr("這個回答%1").arg(modelData.label)
                            ToolTip.visible: hovered
                            ToolTip.delay: 400
                            ToolTip.text: chosen ? qsTr("再按一次取消") : qsTr("記下這個回答%1,累積成 AI 問答答對的比例").arg(modelData.label)
                            onClicked: Backend.rateAnswer(entry.index, modelData.key)
                        }
                    }
                    // 存成筆記(第 5 代):附在引用的檔案上,問題詳情看得到
                    ActionButton {
                        objectName: "saveAnswerNote"
                        implicitHeight: 30
                        glyph: Constants.icoSave
                        primary: false
                        enabled: !(entry.modelData.saved === true)
                        text: entry.modelData.saved === true ? qsTr("已存成筆記") : qsTr("存成筆記")
                        onClicked: Backend.saveAnswerNote(entry.index)
                    }
                }
            }
        }
    }

    // 你評過的回答:有用與答錯各幾個(這個專案)
    Txt {
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 6
        visible: Backend.answerFeedback.rated > 0
        muted: true
        font.pixelSize: Constants.sizeTiny
        text: Constants.plural(qsTr("你評過 %1 個回答:有用 %2、答錯 %3").arg(Backend.answerFeedback.rated)
              .arg(Backend.answerFeedback.useful).arg(Backend.answerFeedback.wrong))
    }
}
