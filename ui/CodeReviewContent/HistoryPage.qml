import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 歷史:兩種紀錄。檢測紀錄:評級的變化、每一次檢測、這次比上次修好了什麼(點一次檢測可以回頭看當時的結果)。
// 修改紀錄:每一次匯出的修改包、匯入的回報、確認與重新檢測的結果。
Item {
    id: page

    property string mode: "scans"

    readonly property int side: Constants.side
    // 比較任意兩次檢測:選了兩個版本之後,右邊兩張卡片改成列這兩版之間新出現與修好的問題
    readonly property var comparison: Backend.scanComparison
    readonly property bool comparing: page.mode === "scans" && comparison.active === true
    // 兩個選單跟著目前的比較(例如從別的地方開始的比較)
    onComparisonChanged: if (comparison.active) { fromPicker.pick(comparison.fromId); toPicker.pick(comparison.toId) }
    readonly property var versions: Backend.history.slice().reverse().map(function (h) {
        return { "value": h.id, "text": qsTr("第 %1 版  %2").arg(h.version).arg(h.finishedAt) }
    })

    // 頁首的一句話:排在右邊的切換鈕左邊,放不下就折行(不會壓到切換鈕)。次數是 1 時用單數的句子(英文 once / 1 fix pack)
    Txt {
        id: title
        objectName: "historyTitle"
        x: page.side
        y: 20
        width: Math.max(0, modeSwitch.x - page.side - 16)
        wrapMode: Text.WordWrap
        font.pixelSize: Constants.sizeSmall
        muted: true
        text: page.comparing ? qsTr("第 %1 版到第 %2 版:新出現 %3 個、修好 %4 個、兩次都在 %5 個")
                               .arg(page.comparison.fromVersion).arg(page.comparison.toVersion)
                               .arg(page.comparison.newCount).arg(page.comparison.fixedCount).arg(page.comparison.bothCount)
            : page.mode === "scans" ? (Backend.history.length === 1 ? qsTr("這個專案檢測過 1 次")
                                       : Constants.plural(qsTr("這個專案檢測過 %1 次").arg(Backend.history.length)))
            : page.mode === "runs" ? (Backend.scanRuns.length === 1 ? qsTr("這個專案按過 1 次開始檢測(成功、失敗、取消、中斷都有記錄)")
                                      : Constants.plural(qsTr("這個專案按過 %1 次開始檢測(成功、失敗、取消、中斷都有記錄)").arg(Backend.scanRuns.length)))
            : Backend.fixBatches.length === 1 ? qsTr("這個專案匯出過 1 次修改包")
            : Constants.plural(qsTr("這個專案匯出過 %1 次修改包").arg(Backend.fixBatches.length))
    }

    // 比較兩個版本:起點、終點(順序不拘,一律從舊的比到新的)
    Row {
        id: compareBar
        visible: page.mode === "scans" && Backend.history.length >= 2
        x: page.side
        anchors.top: title.bottom
        anchors.topMargin: 14
        spacing: 8
        Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("比較"); muted: true; font.pixelSize: Constants.sizeSmall }
        Picker {
            id: fromPicker
            objectName: "compareFrom"
            width: 210
            model: page.versions
            Accessible.name: qsTr("比較的起點")
            Component.onCompleted: currentIndex = Math.min(1, count - 1)
        }
        Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("和"); muted: true; font.pixelSize: Constants.sizeSmall }
        Picker {
            id: toPicker
            objectName: "compareTo"
            width: 210
            model: page.versions
            Accessible.name: qsTr("比較的終點")
        }
        ActionButton {
            text: qsTr("比較")
            glyph: Constants.icoSwap
            enabled: fromPicker.currentValue !== toPicker.currentValue
            ToolTip.visible: hovered
            ToolTip.text: enabled ? qsTr("列出這兩版之間新出現與修好的問題") : qsTr("選兩個不同的版本")
            onClicked: Backend.compareScans(fromPicker.currentValue, toPicker.currentValue)
        }
        ActionButton {
            visible: page.comparing
            text: qsTr("回到和前一版比")
            glyph: Constants.icoReset
            onClicked: Backend.clearComparison()
        }
    }

    Segmented {
        id: modeSwitch
        objectName: "historyModeSwitch"
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.verticalCenter: title.verticalCenter
        segmentWidth: 100
        options: [{ "key": "scans", "label": qsTr("檢測紀錄") }, { "key": "runs", "label": qsTr("每一次執行") },
                  { "key": "fixes", "label": qsTr("修改紀錄") }]
        value: page.mode
        onChosen: function(key) { page.mode = key }
    }

    ScanRuns {
        visible: page.mode === "runs"
        x: page.side
        anchors.top: title.bottom
        anchors.topMargin: 16
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: parent.width - page.side * 2
    }

    FixHistory {
        visible: page.mode === "fixes"
        x: page.side
        anchors.top: title.bottom
        anchors.topMargin: 16
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: parent.width - page.side * 2
    }

    Card {
        id: trendCard
        visible: page.mode === "scans"
        x: page.side
        anchors.top: compareBar.visible ? compareBar.bottom : title.bottom
        anchors.topMargin: 16
        width: parent.width - page.side * 2
        height: compareBar.visible ? 210 : 250            // 多了一列比較的選擇:圖矮一點,下面的清單不變短
        title: qsTr("評級的變化")
        note: qsTr("每一次檢測當時的評級;最新一次是現在的評級")

        TrendChart { anchors.fill: parent }
    }

    Card {
        id: scansCard
        objectName: "historyScansCard"
        visible: page.mode === "scans"
        x: page.side
        anchors.top: trendCard.bottom
        anchors.topMargin: Constants.gutter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: (parent.width - page.side * 2 - Constants.gutter) * 0.5
        title: qsTr("每一次檢測")
        note: qsTr("點一列回看當時的結果。「還沒處理」只算確認的問題,不含僅供參考與已標記的")

        ListView {
            anchors.fill: parent
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            // 新的在上面
            model: Backend.history.slice().reverse()
            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: "#" + scanRow.modelData.version + " " + scanRow.modelData.finishedAt
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, scanRow, null, -1) }
                id: scanRow
                required property var modelData
                width: ListView.view.width
                height: 54
                hoverEnabled: true
                background: Rectangle {
                    radius: Constants.radius
                    color: scanRow.modelData.current ? Constants.tint(Constants.primary, 0.14)
                         : scanRow.hovered ? Constants.tint(Constants.ink, 0.05) : "transparent"
                    border.width: scanRow.visualFocus ? 2 : 0
                    border.color: Constants.focus
                }
                contentItem: Item {
                    Text {
                        textFormat: Text.PlainText
                        id: number
                        x: 8
                        anchors.verticalCenter: parent.verticalCenter
                        width: 48
                        text: "#" + scanRow.modelData.version
                        font.family: Constants.numberFamily
                        font.pixelSize: Constants.sizeLead
                        font.weight: Font.DemiBold
                        color: scanRow.modelData.current ? Constants.primary : Constants.inkMuted
                    }
                    // 左邊:日期;下一行小字:花了多久、是不是目前顯示的這一版。右邊的數字先排好,左邊的字最多排到它們前面,放不下就用 … 收尾
                    Column {
                        anchors.left: number.right
                        anchors.right: newText.left
                        anchors.rightMargin: 16
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 1
                        // 第一行:日期(日期一定完整顯示)
                        Txt {
                            width: parent.width
                            elide: Text.ElideRight
                            text: scanRow.modelData.finishedAt
                            font.pixelSize: Constants.sizeSmall
                        }
                        // 第二行:用哪一種方式檢測(快速、實測、標準、深度、完整,各一個顏色)、花了多久、是不是目前顯示的這一版
                        Row {
                            width: parent.width
                            spacing: 6
                            Txt {
                                id: modeText
                                visible: text !== ""
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                                color: Constants.modeColor(scanRow.modelData.mode)
                                text: (Constants.tx(scanRow.modelData.modeLabel) || "") !== "" ? qsTr("%1檢測").arg(Constants.tx(scanRow.modelData.modeLabel)) : ""
                            }
                            Txt {
                                width: Math.max(0, parent.width - (modeText.visible ? modeText.width + 6 : 0))
                                elide: Text.ElideRight
                                visible: text !== ""
                                color: scanRow.modelData.current ? Constants.primary : Constants.inkFaint
                                font.pixelSize: 11
                                // 找到的總數寫在這裡當參考,並且說明裡面有多少不算在「還沒處理」
                                text: {
                                    var d = scanRow.modelData, rest = []
                                    if ((d.reference || 0) > 0) rest.push(qsTr("僅供參考 %1").arg(d.reference))
                                    if ((d.marked || 0) > 0) rest.push(qsTr("已標記 %1").arg(d.marked))
                                    return [d.compacted ? qsTr("只留摘要") : "",
                                        (d.seconds || 0) > 0 ? qsTr("花了 %1").arg(d.duration) : "",
                                            qsTr("共找到 %1 個").arg(d.count) + (rest.length ? qsTr("(%1)").arg(rest.join(Constants.listSep)) : ""),
                                            d.current ? qsTr("目前顯示") : ""].filter(function (s) { return s !== "" }).join(" · ")
                                }
                            }
                        }
                    }
                    Txt {
                        id: countText
                        anchors.right: scoreText.left
                        anchors.rightMargin: 20
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: Constants.sizeSmall
                        font.weight: (scanRow.modelData.open || 0) > 0 ? Font.DemiBold : Font.Normal
                        color: (scanRow.modelData.open || 0) > 0 ? Constants.ink : Constants.ok
                        text: (scanRow.modelData.open || 0) > 0
                              ? (scanRow.modelData.latest ? qsTr("還沒處理 %1").arg(scanRow.modelData.open) : qsTr("當時還沒處理 %1").arg(scanRow.modelData.open))
                              : qsTr("都處理了")
                    }
                    // 這一版比前一版:新出現幾個、修好幾個
                    Txt {
                        id: fixedText
                        anchors.right: countText.left
                        anchors.rightMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: Constants.sizeSmall
                        color: Constants.ok
                        text: !scanRow.modelData.first && scanRow.modelData.fixedCount > 0
                              ? qsTr("修好 %1").arg(scanRow.modelData.fixedCount) : ""
                    }
                    Txt {
                        id: newText
                        anchors.right: fixedText.left
                        anchors.rightMargin: fixedText.text !== "" ? 12 : 0
                        anchors.verticalCenter: parent.verticalCenter
                        visible: !scanRow.modelData.first
                        // 看不見時不佔位置:左邊的日期才排得下(德文的「Keine neuen Befunde」以前把日期擠成「20…」)(R7-1)
                        width: visible ? implicitWidth : 0
                        font.pixelSize: Constants.sizeSmall
                        font.weight: scanRow.modelData.newCount > 0 ? Font.Bold : Font.Normal
                        color: scanRow.modelData.newCount > 0 ? Constants.high : Constants.inkFaint
                        text: scanRow.modelData.newCount > 0 ? qsTr("新出現 %1").arg(scanRow.modelData.newCount) : qsTr("沒有新問題")
                    }
                    Text {
                        textFormat: Text.PlainText
                        id: scoreText
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        width: 34
                        horizontalAlignment: Text.AlignRight
                        // 評級(A 到 E),和總覽同一套;不顯示分數
                        text: scanRow.modelData.grade || ""
                        font.family: Constants.numberFamily
                        font.pixelSize: 24
                        font.weight: Font.Bold
                        color: Constants.gradeColor(scanRow.modelData.grade || "")
                    }
                }
                onClicked: Backend.loadScanSmooth(modelData.id)
            }
        }
    }

    // 這一版新出現的問題:點一個直接看明細
    Card {
        id: newCard
        visible: page.mode === "scans"
        anchors.left: scansCard.right
        anchors.leftMargin: Constants.gutter
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: scansCard.top
        height: Math.round((scansCard.height - Constants.gutter) * 0.56)
        title: page.comparing ? qsTr("第 %1 版到第 %2 版新出現的問題").arg(page.comparison.fromVersion).arg(page.comparison.toVersion)
                              : qsTr("這一版新出現的問題")
        note: page.comparing ? (page.comparison.loading ? qsTr("正在比較…") : page.comparison.newCount > page.comparison["new"].length
                                ? qsTr("%1 個(列出最嚴重的 %2 個)").arg(page.comparison.newCount).arg(page.comparison["new"].length)
                                : qsTr("%1 個").arg(page.comparison.newCount))
            : Backend.hasDiff ? qsTr("%1 個").arg(Backend.newList.length) : ""

        Txt {
            visible: page.comparing ? !page.comparison.loading && page.comparison.newCount === 0 : Backend.newList.length === 0
            width: parent.width
            wrapMode: Text.WordWrap
            muted: true
            lineHeight: 1.45
            text: page.comparing ? qsTr("這兩版之間沒有新出現的問題。")
                : Backend.hasDiff ? qsTr("和前一版比,這一版沒有新出現的問題。左邊點別的版本,可以看那一版當時新出現了什麼。")
                                  : qsTr("第一次檢測沒有可以比較的對象。")
        }
        ListView {
            anchors.fill: parent
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: page.comparing ? page.comparison["new"] : Backend.newList
            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: newRow.modelData.title
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, newRow, null, -1) }
                id: newRow
                required property var modelData
                width: ListView.view.width
                height: 50
                hoverEnabled: true
                background: Rectangle {
                    radius: Constants.radius
                    color: newRow.hovered ? Constants.hover : "transparent"
                    border.width: newRow.visualFocus ? 2 : 0
                    border.color: Constants.focus
                }
                contentItem: Item {
                    Rectangle {
                        id: newDot
                        x: 6
                        y: 10
                        width: 8
                        height: 8
                        radius: 4
                        color: Constants.severityColor(newRow.modelData.severity)
                    }
                    Txt {
                        anchors.left: newDot.right
                        anchors.leftMargin: 10
                        anchors.right: parent.right
                        anchors.rightMargin: 8
                        y: 4
                        text: (newRow.modelData.reappeared ? qsTr("(復發)") : "") + newRow.modelData.title
                        elide: Text.ElideRight
                    }
                    Txt {
                        anchors.left: newDot.right
                        anchors.leftMargin: 10
                        anchors.right: parent.right
                        anchors.rightMargin: 8
                        y: 26
                        text: Constants.severityLabel(newRow.modelData.severity) + "  " + newRow.modelData.location + "  " + newRow.modelData.ruleId
                        elide: Text.ElideMiddle
                        muted: true
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                    }
                }
                onClicked: Backend.showFinding(modelData.fingerprint)
            }
        }
    }

    Card {
        visible: page.mode === "scans"
        anchors.left: scansCard.right
        anchors.leftMargin: Constants.gutter
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: newCard.bottom
        anchors.topMargin: Constants.gutter
        anchors.bottom: scansCard.bottom
        title: page.comparing ? qsTr("第 %1 版到第 %2 版修好的問題").arg(page.comparison.fromVersion).arg(page.comparison.toVersion)
                              : qsTr("這一版修好的問題")
        note: page.comparing ? (page.comparison.loading ? qsTr("正在比較…") : page.comparison.fixedCount > page.comparison.fixed.length
                                ? qsTr("%1 個(列出最嚴重的 %2 個)").arg(page.comparison.fixedCount).arg(page.comparison.fixed.length)
                                : qsTr("%1 個").arg(page.comparison.fixedCount))
            : Backend.hasDiff ? qsTr("%1 個").arg(Backend.fixedList.length) : ""

        Txt {
            visible: page.comparing ? !page.comparison.loading && page.comparison.fixedCount === 0 : Backend.fixedList.length === 0
            width: parent.width
            wrapMode: Text.WordWrap
            muted: true
            lineHeight: 1.45
            text: page.comparing ? qsTr("這兩版之間沒有修好的問題。")
                : Backend.hasDiff ? qsTr("和前一版比,這一版沒有修好的問題。")
                                  : qsTr("第一次檢測沒有可以比較的對象。")
        }

        ListView {
            anchors.fill: parent
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: page.comparing ? page.comparison.fixed : Backend.fixedList
            delegate: Item {
                required property var modelData
                width: ListView.view.width
                height: 50
                Icon {
                    id: done
                    x: 4
                    y: 8
                    glyph: Constants.icoCheck
                    size: 14
                    color: Constants.ok
                }
                Txt {
                    anchors.left: done.right
                    anchors.leftMargin: 10
                    anchors.right: parent.right
                    y: 4
                    text: modelData.title
                    elide: Text.ElideRight
                }
                Txt {
                    anchors.left: done.right
                    anchors.leftMargin: 10
                    anchors.right: parent.right
                    y: 26
                    text: modelData.location + "  " + modelData.ruleId
                    elide: Text.ElideMiddle
                    muted: true
                    font.family: Constants.codeFamily
                    font.pixelSize: Constants.sizeTiny
                }
            }
        }
    }
}
