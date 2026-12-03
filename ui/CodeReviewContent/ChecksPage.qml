import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 檢查項目總表:這個工具會檢查的每一件事,以及這次檢測裡每一項的結果。
// 像健檢報告的檢查表:正常的不強調,有發現的用紅字,不適用或沒執行的寫明原因。
Item {
    id: page

    property string show: "all"       // all / found / skipped
    readonly property var summary: Backend.checkSummary
    readonly property var matched: Backend.checks.filter(function (r) {
        return page.show === "all" ? true
             : page.show === "found" ? r.state === "found"
             : r.state === "na" || r.state === "notrun" || r.state === "failed"
    })
    // 在每一組前面插入一列組名
    // 最前面:每種語言檢查到什麼程度;最後面:這次略過沒檢查的檔案
    function info(name, what, languages, reason) {
        return { "group": "", "name": name, "what": what, "languages": languages,
                 "state": "info", "reason": reason, "count": 0, "id": "" }
    }
    function head(name) {
        return { "header": true, "group": name, "name": name, "what": "", "languages": "",
                 "state": "header", "reason": "", "count": 0, "id": "" }
    }
    readonly property var rows: {
        var out = [], group = ""
        if (page.show === "all" && Backend.languageDepth.length > 0) {
            out.push(page.head(qsTr("每種語言檢查到什麼程度")))
            Backend.languageDepth.forEach(function (d) {
                var on = d.tools.filter(function (t) { return t.installed }).map(function (t) { return t.name })
                var off = d.tools.filter(function (t) { return !t.installed }).map(function (t) { return t.name })
                var result = on.length > 0 ? qsTr("外部工具:%1。").arg(on.join(Constants.listSep)) : qsTr("沒有可用的外部工具。")
                if (off.length > 0)
                    result = Constants.joinText(result, qsTr("沒安裝:%1。").arg(off.join(Constants.listSep)))
                out.push(page.info(Constants.plural(qsTr("%1(%2 個檔案)").arg(d.label).arg(d.files)),
                                   d.dataflow ? qsTr("內建規則、依賴圖、資料流與資料庫分析、AI 審查")
                                              : qsTr("內建規則、依賴圖、AI 審查;沒有資料流分析"),
                                   d.label, result))
            })
        }
        if (page.show === "all" && Backend.languageSupport.length > 0) {
            // Argus 支援的每一種語言(不只這個專案有的):深 = 規則、依賴圖、資料流與資料庫、外部工具、AI;
            // 中 = 規則、依賴圖、外部工具、AI;淺 = 規則、依賴圖、AI,沒有外部工具也沒有資料流
            out.push(page.head(qsTr("Argus 支援的語言")))
            Backend.languageSupport.forEach(function (d) {
                var tools = d.tools.length === 0 ? qsTr("沒有專用的外部工具")
                          : qsTr("外部工具:") + d.tools.map(function (t) { return t.name + (t.installed ? "" : qsTr("(沒安裝)")) }).join(Constants.listSep)
                var depth = ({ "深": qsTr("深"), "中": qsTr("中"), "淺": qsTr("淺") })[d.depth] || d.depth
                out.push(page.info(qsTr("%1:檢查深度 %2").arg(d.label).arg(depth),
                                   Constants.plural(qsTr("內建規則 %1 條、依賴圖、AI 審查").arg(d.rules))
                                   + (d.dataflow ? qsTr("、資料流與資料庫分析") : qsTr(";沒有資料流分析")),
                                   d.label, tools + qsTr("。")))
            })
        }
        for (var i = 0; i < matched.length; i++) {
            if (matched[i].group !== group) {
                group = matched[i].group
                out.push({ "header": true, "group": group, "name": group, "what": "", "languages": "",
                           "state": "header", "reason": "", "count": 0, "id": "" })
            }
            out.push(matched[i])
        }
        if (page.show !== "found" && Backend.skippedTotal > 0) {
            out.push(page.head(qsTr("略過沒檢查的檔案(%1 個)").arg(Backend.skippedTotal)))
            Backend.skippedFiles.forEach(function (f) {
                out.push(page.info(f.path, f.reason, "", qsTr("沒有檢查")))
            })
        }
        return out
    }

    Txt {
        id: lead
        x: Constants.side
        y: 20
        width: parent.width - Constants.side * 2 - filters.width - 24
        wrapMode: Text.WordWrap
        color: Constants.inkMuted
        lineHeight: 1.4
        text: Constants.plural(qsTr("共 %1 項檢查。這次執行了 %2 項,其中 %3 項發現問題;%4 項不適用於這個專案;%5 項沒有執行。")
                  .arg(page.summary.total).arg(page.summary.ran).arg(page.summary.found)
                  .arg(page.summary.na).arg(page.summary.notrun))
    }

    // 篩選:選取的底色在三個選項之間滑動。用共用的 Segmented(R7-1):每一格照字的長度變寬,
    // 德文的「Nicht zutreffend oder nicht gelaufen」不會超出那一格;左邊的說明讓出位置(會折行)
    Segmented {
        id: filters
        anchors.right: parent.right
        anchors.rightMargin: Constants.side
        y: 15
        segmentWidth: 122
        maxWidth: page.width - Constants.side * 2 - 360
        options: [
            { "key": "all", "label": qsTr("全部") },
            { "key": "found", "label": qsTr("發現問題") },
            { "key": "skipped", "label": qsTr("不適用或沒執行") }
        ]
        value: page.show
        onChosen: function(key) { page.show = key }
    }

    Rectangle {
        id: sheet
        x: Constants.side
        // 說明折成好幾行時(德文、法文比較長),表格從說明下面開始,不蓋住最後一行
        y: Math.max(filters.y + filters.height, lead.y + lead.height) + 18
        height: parent.height - y - Constants.side
        width: parent.width - Constants.side * 2
        radius: Constants.cardRadius
        color: Constants.card
        clip: true

        // 欄位:全部列共用同一組位置
        readonly property int colWhat: Math.round(width * 0.25)
        readonly property int colLang: Math.round(width * 0.60)
        readonly property int colResult: Math.round(width * 0.71)

        Item {
            id: head
            width: parent.width
            height: 42
            Repeater {
                model: [
                    { "x": Constants.pad, "label": qsTr("檢查項目") },
                    { "x": sheet.colWhat, "label": qsTr("檢查什麼") },
                    { "x": sheet.colLang, "label": qsTr("適用語言") },
                    { "x": sheet.colResult, "label": qsTr("這次的結果") }
                ]
                delegate: Txt {
                    required property var modelData
                    x: modelData.x
                    anchors.verticalCenter: parent.verticalCenter
                    text: modelData.label
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    font.weight: Font.Bold
                }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Constants.line }
        }

        Txt {
            anchors.centerIn: parent
            visible: page.matched.length === 0
            color: Constants.inkFaint
            text: page.show === "found" ? qsTr("這次沒有任何一項發現問題。") : qsTr("沒有符合的項目。")
        }

        ListView {
            id: list
            anchors.top: head.bottom
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 8
            width: parent.width
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: page.rows

            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: row.modelData.name || ""
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, row, null, -1) }
                id: row

                required property var modelData
                readonly property bool header: modelData.state === "header"
                readonly property bool found: modelData.state === "found"
                readonly property bool idle: modelData.state === "na" || modelData.state === "notrun"

                width: ListView.view.width
                // 名稱與「檢查什麼」折行(德文、法文、日文比較長,以前用 … 收起來看不到重點);列高照最高的那一欄(R7-1)
                height: header ? Math.max(46, nameText.implicitHeight + 26)
                               : Math.max(40, result.implicitHeight + 20, nameText.implicitHeight + 20, whatText.implicitHeight + 22)
                hoverEnabled: found
                enabled: found          // 只有發現問題的那幾列可以點進去

                background: Rectangle {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    radius: Constants.radius
                    color: row.hovered ? Constants.raised : "transparent"
                    border.width: row.visualFocus ? 2 : 0
                    border.color: Constants.focus
                    Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                }

                contentItem: Item {
                    Txt {
                        id: nameText
                        x: Constants.pad
                        y: row.header ? 20 : 10
                        width: row.header ? parent.width - Constants.pad * 2 : sheet.colWhat - Constants.pad - 16
                        text: row.modelData.name
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                        font.weight: row.header ? Font.Bold : Font.Normal
                        color: row.idle ? Constants.inkFaint : Constants.ink
                    }
                    Txt {
                        id: whatText
                        x: sheet.colWhat
                        y: 11
                        width: sheet.colLang - sheet.colWhat - 20
                        text: row.modelData.what
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        lineHeight: 1.2
                        elide: Text.ElideRight
                        color: row.idle ? Constants.inkGhost : Constants.inkMuted
                        font.pixelSize: Constants.sizeSmall
                    }
                    Txt {
                        x: sheet.colLang
                        y: 11
                        width: sheet.colResult - sheet.colLang - 16
                        text: row.modelData.languages
                        elide: Text.ElideRight
                        color: row.idle ? Constants.inkGhost : Constants.inkFaint
                        font.pixelSize: Constants.sizeSmall
                    }
                    Txt {
                        id: result
                        visible: !row.header
                        x: sheet.colResult
                        y: 10
                        width: parent.width - sheet.colResult - Constants.pad - (row.found ? 22 : 0)
                        wrapMode: Text.WordWrap
                        lineHeight: 1.3
                        font.weight: row.found || row.modelData.state === "failed" ? Font.Bold : Font.Normal
                        font.pixelSize: row.idle || row.modelData.state === "info" ? Constants.sizeSmall : Constants.sizeBody
                        // 紅字是異常;正常用一般墨色;不適用與沒執行用淡色並寫明原因
                        color: row.found || row.modelData.state === "failed" ? Constants.critical
                             : row.modelData.state === "clean" ? Constants.ok
                             : row.modelData.state === "info" ? Constants.inkMuted : Constants.inkFaint
                        text: row.found ? qsTr("發現 %1 個").arg(row.modelData.count)
                            : row.modelData.state === "clean" ? qsTr("正常")
                            : row.modelData.state === "info" ? row.modelData.reason
                            : row.modelData.state === "na" ? qsTr("不適用:%1").arg(row.modelData.reason)
                            : row.modelData.state === "failed" ? qsTr("執行失敗:%1。可以到「設定 → 異常紀錄」看原因。").arg(row.modelData.reason)
                            : qsTr("沒有執行:%1").arg(row.modelData.reason)
                    }
                    Icon {
                        visible: row.found
                        anchors.right: parent.right
                        anchors.rightMargin: Constants.pad
                        y: 14
                        glyph: Constants.icoNext
                        size: 11
                        color: Constants.inkFaint
                    }
                }
                onClicked: Backend.showCheck(modelData.id)
            }
        }
    }
}
