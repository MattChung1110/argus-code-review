import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 費用:這個專案的 AI 用了多少 token、花了多少錢,下一次檢測預計多少。
// 上面一排是總數;中間是下一次檢測的預估(依這次真的要送 AI 的行數);下面是每一次檢測的明細。
Flickable {
    id: page

    readonly property int side: Constants.side
    readonly property var use: Backend.usage
    readonly property var scans: use.scans || []
    readonly property var chartScans: scans.slice(0, 120)        // 長條圖只畫最近 120 次檢測(scans 是新的在前)
    function money(value) { return "US$ " + Number(value || 0).toFixed(value >= 100 ? 0 : 2) }
    function count(value) { return Number(value || 0).toLocaleString(Qt.locale("en_US"), "f", 0) }
    function compact(value) {
        var v = Number(value || 0)
        return v >= 1e6 ? (v / 1e6).toFixed(2) + " M" : v >= 1e3 ? (v / 1e3).toFixed(1) + " K" : String(v)
    }

    contentWidth: width
    contentHeight: column.height + side * 2
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    ScrollBar.vertical: ScrollBar {}
    // 鍵盤:Tab 移到這裡,上下鍵、PageUp/PageDown、Home/End 捲動整頁
    activeFocusOnTab: true
    Accessible.role: Accessible.Pane
    Accessible.name: qsTr("用量")
    Keys.onPressed: function (event) { event.accepted = Constants.scrollKeys(event, page) }
    ScrollFocus { area: page }

    Column {
        id: column
        x: page.side
        y: 20
        width: page.width - page.side * 2
        spacing: Constants.gutter

        // ---- 總數 ----
        Row {
            id: tiles
            width: parent.width
            spacing: 14
            readonly property real tileWidth: (width - spacing * 4) / 5
            Repeater {
                model: [
                    { "label": qsTr("AI 總金額"), "value": page.money(page.use.cost), "tone": Constants.ink,
                      "note": (page.use.reviewCost || 0) > 0 ? qsTr("檢測 %1 + 檢查回報 %2").arg(page.money(page.use.scanCost)).arg(page.money(page.use.reviewCost))
                                                            : Constants.plural(qsTr("%1 次檢測用到 AI").arg(page.use.aiScans || 0)) },
                    { "label": qsTr("AI 總 token"), "value": page.compact(page.use.tokens), "tone": Constants.ink,
                      "note": qsTr("輸入 %1 · 輸出 %2").arg(page.compact(page.use.inputTokens)).arg(page.compact(page.use.outputTokens)) },
                    { "label": qsTr("每解決一個問題"), "value": (page.use.resolved || 0) > 0 ? page.money(page.use.perResolved) : "—",
                      "tone": Constants.ink, "note": qsTr("已解決 %1 個").arg(page.use.resolved || 0) },
                    { "label": qsTr("沿用結果省下"), "value": page.money(page.use.saved), "tone": Constants.phaseAct,
                      "note": Constants.plural(qsTr("%1 行沒改,不用重新送 AI").arg(page.count(page.use.reusedLines))) },
                    { "label": qsTr("最近 7 天花了"), "value": page.money(page.use.last7), "tone": Constants.ink,
                      "note": (page.use.last7 || 0) > 0
                              ? qsTr("每天都照這樣用,一個月大約 %1。最近 30 天實際花了 %2").arg(page.money(page.use.monthPace)).arg(page.money(page.use.last30))
                              : qsTr("最近 30 天實際花了 %1").arg(page.money(page.use.last30)) }
                ]
                delegate: Rectangle {
                    id: tile
                    required property var modelData
                    width: tiles.tileWidth
                    height: 104
                    radius: Constants.cardRadius
                    color: Constants.card
                    // 名稱或說明被 … 收起來時(德文、法文比較長),滑過去看完整的字(R7-1)
                    HoverHandler { id: tileHover }
                    ToolTip.visible: tileHover.hovered && (tileLabel.truncated || tileNote.truncated)
                    ToolTip.delay: 400
                    ToolTip.text: modelData.label + "\n" + modelData.note
                    Column {
                        x: 18; y: 16
                        width: parent.width - 36
                        spacing: 6
                        Txt { id: tileLabel; width: parent.width; elide: Text.ElideRight; text: modelData.label; muted: true; font.pixelSize: Constants.sizeSmall }
                        Text {
                            textFormat: Text.PlainText
                            width: parent.width
                            elide: Text.ElideRight
                            text: modelData.value
                            font.family: Constants.numberFamily
                            font.pixelSize: 28
                            font.weight: Font.DemiBold
                            color: modelData.tone
                        }
                        Txt { id: tileNote; width: parent.width; elide: Text.ElideRight; text: modelData.note; font.pixelSize: Constants.sizeTiny; color: Constants.inkFaint }
                    }
                }
            }
        }

        // ---- 下一次檢測預計 ----
        Card {
            width: parent.width
            height: forecastColumn.height + 78
            title: qsTr("下一次檢測預計的費用")
            note: (page.use.costCap || 0) > 0 ? qsTr("每次檢測的費用上限 %1").arg(page.money(page.use.costCap)) : qsTr("沒有設定費用上限")
            Column {
                id: forecastColumn
                width: parent.width
                spacing: 8
                // 檢測方式的標籤照最長的那個排寬度(「Vollständiger Scan」不會超出膠囊),金額對齊(R7-1)
                FontMetrics { id: badgeMetrics; font.family: Constants.textFamily; font.pixelSize: Constants.sizeSmall; font.weight: Font.DemiBold }
                readonly property real badgeWidth: {
                    var widest = 0
                    if (!(badgeMetrics.font.pixelSize > 0))
                        return 92
                    var rows = page.use.forecast || []
                    for (var i = 0; i < rows.length; i++)
                        widest = Math.max(widest, badgeMetrics.advanceWidth(rows[i].label || ""))
                    return Math.max(92, Math.ceil(widest) + 24)
                }
                Repeater {
                    model: page.use.forecast || []
                    delegate: Item {
                        id: line
                        required property var modelData
                        width: forecastColumn.width
                        height: 40
                        Rectangle {
                            id: badge
                            anchors.verticalCenter: parent.verticalCenter
                            width: forecastColumn.badgeWidth; height: 26; radius: 13
                            color: Constants.tint(Constants.modeColor(line.modelData.mode), 0.16)
                            Txt { anchors.centerIn: parent; text: line.modelData.label; font.pixelSize: Constants.sizeSmall; font.weight: Font.DemiBold; color: Constants.modeColor(line.modelData.mode) }
                        }
                        Text {
                            textFormat: Text.PlainText
                            id: price
                            anchors.left: badge.right
                            anchors.leftMargin: 18
                            anchors.verticalCenter: parent.verticalCenter
                            width: 130
                            text: line.modelData.cost < 0 ? "—" : qsTr("約 %1").arg(page.money(line.modelData.cost))
                            font.family: Constants.numberFamily
                            font.pixelSize: 22
                            font.weight: Font.DemiBold
                            color: line.modelData.overCap ? Constants.high : Constants.ink
                        }
                        Txt {
                            id: forecastNote
                            anchors.left: price.right
                            anchors.leftMargin: 14
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            elide: Text.ElideRight
                            HoverHandler { id: noteHover }
                            ToolTip.visible: noteHover.hovered && forecastNote.truncated
                            ToolTip.delay: 400
                            ToolTip.text: forecastNote.text
                            font.pixelSize: Constants.sizeSmall
                            color: Constants.inkMuted
                            text: Constants.joinText(line.modelData.cost < 0 ? qsTr("這種方式還沒有檢測紀錄,沒辦法估;先用它檢測一次,之後就會有。") : "",
                                                     Constants.plural(qsTr("要送 AI %1 行").arg(page.count(line.modelData.freshLines))))
                                  + (line.modelData.reason ? qsTr("(%1)").arg(line.modelData.reason) : "")
                                  + (line.modelData.samples > 0 ? Constants.plural(qsTr(";每千行約 %1,依 %2 次檢測").arg(page.money(line.modelData.perKloc)).arg(line.modelData.samples)) : "")
                                  + (line.modelData.overCap ? qsTr(";超過費用上限,到上限會停下來") : "")
                        }
                    }
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeTiny
                    color: Constants.inkFaint
                    text: qsTr("快速與實測檢測不使用 AI,不花錢。預估是「要送 AI 的行數 × 這台電腦過去每行實際的費用」,實際金額依程式的內容會有出入。")
                }
            }
        }

        // ---- 每一次檢測 ----
        Card {
            width: parent.width
            height: 96 + bars.height + (page.scans.length > 0 ? headRow.height + 4 + Math.min(page.scans.length, 12) * 32 : 40)
            title: qsTr("每一次檢測的用量")
            note: Constants.plural(qsTr("%1 次檢測").arg(page.use.scanCount || 0))

            Txt {
                visible: page.scans.length === 0
                muted: true
                text: qsTr("還沒有檢測紀錄。")
            }
            // 長條:每一次的金額(舊的在左)
            Row {
                id: bars
                visible: page.scans.length > 0
                width: parent.width
                height: 92
                spacing: Math.max(2, Math.min(10, (width - page.chartScans.length * 14) / Math.max(1, page.chartScans.length)))
                Repeater {
                    model: page.chartScans.slice().reverse()       // 最近 120 次(再多長條會擠到看不見,也白建項目)
                    delegate: Item {
                        id: bar
                        required property var modelData
                        width: Math.max(6, Math.min(34, (bars.width - (page.chartScans.length - 1) * bars.spacing) / Math.max(1, page.chartScans.length)))
                        height: bars.height
                        Rectangle {
                            anchors.bottom: parent.bottom
                            width: parent.width
                            height: Math.max(2, (bars.height - 6) * (page.use.highest > 0 ? bar.modelData.cost / page.use.highest : 0))
                            radius: 3
                            color: barHover.hovered ? Constants.primaryStrong : Constants.modeColor(bar.modelData.mode)
                        }
                        HoverHandler { id: barHover }
                        ToolTip.visible: barHover.hovered
                        ToolTip.delay: 120
                        ToolTip.text: Constants.plural(qsTr("第 %1 版 %2\n%3 · %4\n%5 tokens").arg(bar.modelData.version).arg(bar.modelData.at)
                                          .arg(Constants.tx(bar.modelData.modeLabel)).arg(page.money(bar.modelData.cost)).arg(page.count(bar.modelData.tokens)))
                    }
                }
            }
            // 明細
            Column {
                visible: page.scans.length > 0
                anchors.top: bars.bottom
                anchors.topMargin: 16
                width: parent.width
                // 欄寬照比例鋪滿整張卡片,右邊不留一大塊空白
                readonly property var shares: [70, 150, 110, 120, 120, 110, 130, 130, 110]
                readonly property var widths: shares.map(function (s) { return Math.floor(s * width / 1050) })
                // 欄名放不下時折成兩行(德文的「An die KI gesendete Zeilen」以前會蓋到隔壁欄)
                Row {
                    id: headRow
                    height: Math.max(30, implicitHeight + 8)
                    Repeater {
                        model: [qsTr("版次"), qsTr("完成時間"), qsTr("檢測方式"), qsTr("輸入 token"), qsTr("輸出 token"), qsTr("金額"),
                                qsTr("送 AI 的行數"), qsTr("沿用的檔案"), qsTr("花的時間")]
                        delegate: Txt {
                            required property string modelData
                            required property int index
                            width: parent.parent.widths[index] - (index >= 3 ? 0 : 6)
                            horizontalAlignment: index >= 3 ? Text.AlignRight : Text.AlignLeft
                            wrapMode: Text.WordWrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                            leftPadding: index >= 3 ? 8 : 0
                            text: modelData
                            font.pixelSize: Constants.sizeTiny
                            color: Constants.inkFaint
                        }
                    }
                }
                Repeater {
                    model: page.scans.slice(0, 12)
                    delegate: Rectangle {
                        id: scanRow
                        required property var modelData
                        required property int index
                        width: parent.width
                        height: 32
                        color: index % 2 === 0 ? Constants.tint(Constants.ink, 0.025) : "transparent"
                        radius: 4
                        Row {
                            anchors.verticalCenter: parent.verticalCenter
                            Repeater {
                                model: [qsTr("第 %1 版").arg(scanRow.modelData.version), scanRow.modelData.at, Constants.tx(scanRow.modelData.modeLabel),
                                        page.count(scanRow.modelData.inputTokens), page.count(scanRow.modelData.outputTokens),
                                        page.money(scanRow.modelData.cost), page.count(scanRow.modelData.freshLines),
                                        scanRow.modelData.reviewedFiles > 0 ? scanRow.modelData.reusedFiles + " / " + scanRow.modelData.reviewedFiles : "—",
                                        scanRow.modelData.seconds >= 60 ? Math.floor(scanRow.modelData.seconds / 60) + qsTr(" 分 ") + (scanRow.modelData.seconds % 60) + qsTr(" 秒")
                                                                         : scanRow.modelData.seconds + qsTr(" 秒")]
                                delegate: Txt {
                                    required property string modelData
                                    required property int index
                                    width: scanRow.parent.widths[index]
                                    horizontalAlignment: index >= 3 ? Text.AlignRight : Text.AlignLeft
                                    elide: Text.ElideRight
                                    text: modelData
                                    font.pixelSize: Constants.sizeSmall
                                    font.family: index >= 3 ? Constants.numberFamily : Constants.textFamily
                                    color: index === 5 ? Constants.ink : Constants.inkMuted
                                }
                            }
                        }
                    }
                }
            }
        }

        // ---- 依檢測方式 ----
        Card {
            width: parent.width
            height: 78 + Math.max(1, (page.use.byMode || []).length) * 36
            title: qsTr("依檢測方式的小計")
            Column {
                id: modeColumn
                width: parent.width
                spacing: 4
                // 名稱照最長的那個排寬度(德文、法文的「完整檢測」比較長),長條從名稱後面開始(R7-1)
                FontMetrics { id: modeMetrics; font.family: Constants.textFamily; font.pixelSize: Constants.sizeBody }
                readonly property real labelWidth: {
                    var widest = 0
                    if (!(modeMetrics.font.pixelSize > 0))
                        return 110
                    var rows = page.use.byMode || []
                    for (var i = 0; i < rows.length; i++)
                        widest = Math.max(widest, modeMetrics.advanceWidth(rows[i].label || ""))
                    return Math.min(240, Math.max(110, Math.ceil(widest) + 4))
                }
                Repeater {
                    model: page.use.byMode || []
                    delegate: Item {
                        id: modeLine
                        required property var modelData
                        width: parent.width
                        height: 32
                        Rectangle { id: modeDot; anchors.verticalCenter: parent.verticalCenter; width: 10; height: 10; radius: 5; color: Constants.modeColor(modeLine.modelData.mode) }
                        Txt { anchors.left: modeDot.right; anchors.leftMargin: 10; anchors.verticalCenter: parent.verticalCenter; width: modeColumn.labelWidth; elide: Text.ElideRight; text: modeLine.modelData.label }
                        Rectangle {
                            x: 20 + modeColumn.labelWidth + 20
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.max(4, (parent.width - 560) * ((page.use.scanCost || 0) > 0 ? modeLine.modelData.cost / page.use.scanCost : 0))
                            height: 8; radius: 4
                            color: Constants.modeColor(modeLine.modelData.mode)
                        }
                        Txt {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            font.pixelSize: Constants.sizeSmall
                            color: Constants.inkMuted
                            text: Constants.plural(qsTr("%1 次 · %2 tokens · %3 · 平均每次 %4").arg(modeLine.modelData.scans).arg(page.compact(modeLine.modelData.tokens))
                                      .arg(page.money(modeLine.modelData.cost)).arg(page.money(modeLine.modelData.average)))
                        }
                    }
                }
                Txt { visible: (page.use.byMode || []).length === 0; muted: true; text: qsTr("還沒有檢測紀錄。") }
            }
        }
    }

    LoadingVeil {
        busy: Backend.usage.loading === true
        expected: 2
        text: qsTr("正在整理用量…")
    }
}
