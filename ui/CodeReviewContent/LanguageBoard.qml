import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 語言總覽(知識庫的第一頁):Argus 能檢查哪些語言,每一種檢查到什麼程度。
//   上面一排數字:支援幾種程式語言、內建規則一共幾條、外部工具裝了幾個、這個專案用到哪幾種。
//   中間:每種語言一張卡,五格的深度(內建規則、依賴圖、AI 審查、專用的外部工具、資料流分析),各自有沒有。
//   下面:程式語言以外會檢查的檔案(設定檔、SQL)。
Rectangle {
    id: board

    color: Constants.bg
    readonly property var langs: visible ? Backend.languageSupport : []
    readonly property var others: visible ? Backend.otherSupport : []
    readonly property var unsupported: visible ? Backend.unsupportedFiles : []
    readonly property var parts: [
        { "key": "rules", "name": qsTr("內建規則") }, { "key": "graph", "name": qsTr("依賴圖") }, { "key": "ai", "name": qsTr("AI 審查") },
        { "key": "tools", "name": qsTr("專用工具") }, { "key": "dataflow", "name": qsTr("資料流") }]
    function has(d, key) {
        return key === "rules" ? d.rules > 0 : key === "tools" ? d.tools.length > 0 : d[key] === true
    }
    function depthTone(score) { return score >= 5 ? Constants.ok : score >= 4 ? Constants.primary : Constants.medium }
    readonly property int ruleTotal: langs.reduce(function (n, d) { return n + d.rules }, 0)
    readonly property int toolTotal: langs.reduce(function (n, d) { return n + d.tools.length }, 0)
    readonly property int toolInstalled: langs.reduce(function (n, d) { return n + d.tools.filter(function (t) { return t.installed }).length }, 0)
    readonly property var used: langs.filter(function (d) { return d.files > 0 })

    Flickable {
        id: boardScroll
        anchors.fill: parent
        clip: true
        contentHeight: column.height + 20
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        // 鍵盤:Tab 移到這裡,上下鍵、PageUp/PageDown、Home/End 捲動(焦點在時四周有外框)
        objectName: "languageBoard"
        activeFocusOnTab: true
        Accessible.role: Accessible.Pane
        Accessible.name: qsTr("語言總覽")
        Keys.onPressed: function (event) { event.accepted = Constants.scrollKeys(event, boardScroll) }
        ScrollFocus {
            area: boardScroll
        }

        Column {
            id: column
            width: parent.width - 8
            spacing: 18

            // ---- 一排數字 ----
            Row {
                spacing: 12
                Repeater {
                    model: [
                        { "value": board.langs.length, "label": qsTr("種程式語言") },
                        { "value": board.ruleTotal, "label": qsTr("條各語言的內建規則") },
                        { "value": board.toolInstalled + " / " + board.toolTotal, "label": qsTr("個專用工具已安裝") },
                        { "value": board.used.length, "label": qsTr("種用在這個專案") }]
                    delegate: Rectangle {
                        required property var modelData
                        width: (column.width - 36) / 4
                        height: 86
                        radius: Constants.cardRadius
                        color: Constants.card
                        Txt {
                            x: 18; y: 14
                            text: String(parent.modelData.value)
                            font.pixelSize: 30
                            font.weight: Font.Bold
                            font.family: Constants.numberFamily
                        }
                        Txt {
                            x: 18
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 14
                            text: parent.modelData.label
                            muted: true
                            font.pixelSize: Constants.sizeSmall
                        }
                    }
                }
            }

            // ---- 深度的說明 ----
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeSmall
                muted: true
                lineHeight: 1.35
                text: qsTr("每種語言的檢查深度分五格:內建規則、依賴圖、AI 審查是每一種都有的;有專用的外部工具(例如 ESLint、gosec)多一格;"
                           + "有資料流分析(追蹤外部輸入一路流到資料庫、指令、檔案)再多一格,目前只有 Python。格數越多,能抓到的問題越多、誤報越少。")
            }

            // ---- 每種語言一張卡 ----
            Flow {
                width: parent.width
                spacing: 12
                Repeater {
                    model: board.langs
                    delegate: Rectangle {
                        id: card
                        required property var modelData
                        width: (column.width - 24) / 3
                        // 五格的名稱折成兩行時(德文、法文),卡片跟著變高(R7-1)
                        height: Math.max(178, facts.y + facts.height + 16)
                        radius: Constants.cardRadius
                        color: Constants.card
                        border.width: modelData.files > 0 ? 1 : 0
                        border.color: Constants.alpha(Constants.primary, 0.45)
                        Txt {
                            id: name
                            x: 16; y: 14
                            text: card.modelData.label
                            font.pixelSize: Constants.sizeTitle
                            font.weight: Font.Bold
                        }
                        Txt {
                            anchors.left: name.right
                            anchors.leftMargin: 10
                            anchors.baseline: name.baseline
                            // 不蓋到右邊的深度
                            width: Math.max(0, depthText.x - x - 10)
                            elide: Text.ElideRight
                            text: card.modelData.files > 0 ? Constants.plural(qsTr("這個專案有 %1 個檔案").arg(card.modelData.files)) : ""
                            font.pixelSize: Constants.sizeTiny
                            color: Constants.primary
                        }
                        Txt {
                            id: depthText
                            anchors.right: parent.right
                            anchors.rightMargin: 16
                            anchors.baseline: name.baseline
                            // 深度是後端的「深、中、淺」:換成介面的語言(和檢查頁同一種寫法),英文不會出現「Depth 深」
                            text: qsTr("深度 %1").arg(({ "深": qsTr("深"), "中": qsTr("中"), "淺": qsTr("淺") })[card.modelData.depth] || card.modelData.depth)
                            font.weight: Font.Bold
                            color: board.depthTone(card.modelData.score)
                        }
                        // 五格:有的亮,沒有的暗
                        Row {
                            id: meter
                            x: 16
                            anchors.top: name.bottom
                            anchors.topMargin: 12
                            spacing: 4
                            Repeater {
                                model: board.parts
                                delegate: Column {
                                    required property var modelData
                                    readonly property bool on: board.has(card.modelData, modelData.key)
                                    spacing: 4
                                    Rectangle {
                                        width: (card.width - 32 - 16) / 5
                                        height: 8
                                        radius: 2
                                        color: parent.on ? board.depthTone(card.modelData.score) : Constants.track
                                    }
                                    Txt {
                                        width: (card.width - 32 - 16) / 5
                                        wrapMode: Text.Wrap
                                        maximumLineCount: 2
                                        elide: Text.ElideRight
                                        text: parent.modelData.name
                                        font.pixelSize: Constants.sizeTiny
                                        color: parent.on ? Constants.ink : Constants.inkGhost
                                        font.strikeout: !parent.on
                                    }
                                }
                            }
                        }
                        Column {
                            id: facts
                            x: 16
                            anchors.top: meter.bottom
                            anchors.topMargin: 12
                            width: card.width - 32
                            spacing: 4
                            Txt {
                                width: parent.width
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeSmall
                                text: Constants.plural(qsTr("內建規則 %1 條,適用的檢查項目 %2 項").arg(card.modelData.rules).arg(card.modelData.checks))
                            }
                            Txt {
                                width: parent.width
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeSmall
                                muted: true
                                text: card.modelData.tools.length === 0 ? qsTr("沒有專用的外部工具")
                                    : qsTr("工具:") + card.modelData.tools.map(function (t) { return t.name + (t.installed ? " ✓" : qsTr("(沒安裝)")) }).join(Constants.listSep)
                            }
                            Txt {
                                width: parent.width
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeSmall
                                muted: true
                                text: card.modelData.dataflow ? qsTr("資料流:追得到外部輸入流到哪裡") : qsTr("資料流:沒有(只靠規則與 AI 看)")
                            }
                        }
                    }
                }
            }

            // ---- 程式語言以外 ----
            Txt {
                text: qsTr("程式語言以外會檢查的檔案")
                font.weight: Font.Bold
            }
            Flow {
                width: parent.width
                spacing: 12
                Repeater {
                    model: board.others
                    delegate: Rectangle {
                        required property var modelData
                        width: (column.width - 24) / 3
                        height: 74
                        radius: Constants.cardRadius
                        color: Constants.card
                        Txt {
                            x: 16; y: 12
                            text: parent.modelData.name
                            font.weight: Font.Bold
                        }
                        Txt {
                            x: 16; y: 36
                            width: parent.width - 32
                            maximumLineCount: 2
                            wrapMode: Text.WordWrap
                            elide: Text.ElideRight
                            text: parent.modelData.what
                            font.pixelSize: Constants.sizeTiny
                            muted: true
                        }
                    }
                }
            }

            // ---- 第 18 代:這個專案裡 Argus 不檢查的程式檔(範圍外的,說清楚) ----
            Txt {
                visible: board.unsupported.length > 0
                text: qsTr("這個專案裡 Argus 不檢查的程式檔")
                font.weight: Font.Bold
            }
            Txt {
                visible: board.unsupported.length > 0
                width: parent.width
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeSmall
                text: board.unsupported.map(function (u) { return qsTr("%1 %2 個").arg(Constants.tx(u.label)).arg(u.count) }).join(Constants.listSep)
                      + qsTr("。這些檔案不在檢測範圍裡,連金鑰也不會找;它們的問題要靠其他工具或人工審查。")
            }
        }
    }
}
