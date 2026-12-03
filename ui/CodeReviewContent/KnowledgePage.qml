import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 知識庫:Argus 用哪些方法檢測。三欄:左邊選分類,中間是清單(可以搜尋),右邊是選到那一筆的內容。
//   規則檢查        固定的工具與規則,每一種檢測方式都一樣。
//   AI 審查的規則   AI 遵守的原則,以及它看的八種問題各自怎麼判斷。
//   AI 檢測方法     專家提案、經過三輪挑戰之後採用的方法;已採用的會寫進給 AI 的提示,是真的用來檢測的。
//   提過但沒有採用  被挑戰否決的提案與原因,留著避免重複提。
// 自己也可以新增 AI 檢測方法:先放在「候選」,按「納入檢測」之後下一次 AI 審查才會用。
Item {
    id: page

    readonly property int side: Constants.side
    readonly property var base: Backend.knowledgeBase
    readonly property var all: base.entries || []
    readonly property var stats: base.summary || ({})
    property string kind: "langs"               // langs(語言總覽)、""、rule、ai(含 AI 的規則與類別)、rejected
    property string group: ""
    property string query: ""
    property string pickedId: ""

    function kindMatches(entry) {
        return kind === "" || kind === "langs" || (kind === "ai" ? entry.kind.indexOf("ai") === 0 : entry.kind === kind)
    }
    readonly property var shown: {
        var out = [], q = query.trim().toLowerCase()
        for (var i = 0; i < all.length; i++) {
            var e = all[i]
            if (!kindMatches(e) || (group !== "" && e.group !== group))
                continue
            if (q !== "" && (e.title + " " + e.what + " " + e.how + " " + e.id + " " + e.group + " " + (e.rules || []).join(" ")).toLowerCase().indexOf(q) < 0)
                continue
            out.push(e)
        }
        return out
    }
    readonly property var groups: {
        var counts = {}, order = []
        for (var i = 0; i < all.length; i++) {
            if (!kindMatches(all[i]))
                continue
            if (counts[all[i].group] === undefined) { counts[all[i].group] = 0; order.push(all[i].group) }
            counts[all[i].group]++
        }
        return order.map(function (name) { return { "name": name, "count": counts[name] } })
    }
    readonly property var picked: {
        for (var i = 0; i < shown.length; i++)
            if (shown[i].id === pickedId)
                return shown[i]
        return shown.length > 0 ? shown[0] : null
    }
    function tone(entry) {
        return entry.kind === "rule" ? Constants.linkNormal : entry.kind === "ai" ? Constants.primary
             : entry.kind === "rejected" ? Constants.inkFaint : Constants.phaseCheck
    }
    function statusTone(status) {
        return status === "adopted" ? Constants.ok : status === "candidate" ? Constants.medium : Constants.inkFaint
    }

    // ---- 上面:這個知識庫有什麼 ----
    Txt {
        id: title
        x: page.side
        y: 20
        // 不蓋到右邊的「新增檢測方法」:放不下時折行(德文、法文的句子比較長)(R7-1)
        width: parent.width - page.side * 2 - addButton.width - 16
        wrapMode: Text.WordWrap
        font.pixelSize: Constants.sizeSmall
        muted: true
        text: Constants.plural(qsTr("%1 個規則檢查,%2 條 AI 審查的規則,%3 個 AI 檢測方法(已採用,會用在 AI 審查)。另有 %4 個候選、%5 個提過但沒有採用。")
              .arg(page.stats.rules || 0).arg(page.stats.aiRules || 0).arg(page.stats.ai || 0).arg(page.stats.candidates || 0).arg(page.stats.rejected || 0))
    }
    ActionButton {
        id: addButton
        glyph: Constants.icoAdd
        anchors.right: parent.right
        anchors.rightMargin: page.side
        y: 12
        primary: false
        text: qsTr("新增檢測方法")
        onClicked: { addError.text = ""; addDialog.open() }
    }

    Field {
        id: search
        x: page.side
        y: Math.max(title.y + title.height + 16, addButton.y + addButton.height + 8)
        width: Math.max(220, Math.min(360, page.width * 0.26))
        placeholderText: qsTr("搜尋名稱、說明或規則代號")
        onTextChanged: page.query = text
    }
    // 自己新增的檢測方法讀不到(檔案壞了):說原因與怎麼處理,內建的照常顯示
    Row {
        objectName: "knowledgeProblem"
        visible: (page.base.problem || "") !== ""
        anchors.left: search.right
        anchors.leftMargin: 16
        anchors.verticalCenter: search.verticalCenter
        width: parent.width - search.width - page.side * 2 - 16
        spacing: 8
        Accessible.role: Accessible.AlertMessage
        Accessible.name: problemText.text
        Icon { glyph: Constants.icoWarning; size: 14; color: Constants.high; anchors.verticalCenter: parent.verticalCenter }
        Txt {
            id: problemText
            width: parent.width - 22
            anchors.verticalCenter: parent.verticalCenter
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
            font.pixelSize: Constants.sizeSmall
            color: Constants.high
            text: (page.base.problem || "") === "" ? "" : qsTr("讀不到自己新增的檢測方法,請照下面的說明處理:%1").arg(page.base.problem)
        }
    }
    Segmented {
        anchors.left: search.right
        anchors.leftMargin: 12
        anchors.verticalCenter: search.verticalCenter
        segmentWidth: 104
        // 右邊留給「列出幾筆」;放不下時(德文、法文)先縮成字的寬度,再不行換成下拉選單(R7-1)
        maxWidth: page.width - page.side - (search.x + search.width + 12) - (countText.visible ? countText.implicitWidth + 16 : 0)
        options: [{ "key": "langs", "label": qsTr("語言總覽") }, { "key": "", "label": qsTr("全部") }, { "key": "rule", "label": qsTr("規則檢查") },
                  { "key": "ai", "label": qsTr("AI 審查") }, { "key": "practice", "label": qsTr("審查做法") },
                  { "key": "rejected", "label": qsTr("沒有採用") }]
        value: page.kind
        onChosen: function (key) { page.kind = key; page.group = "" }
    }
    Txt {
        id: countText
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.verticalCenter: search.verticalCenter
        muted: true
        font.pixelSize: Constants.sizeSmall
        visible: page.kind !== "langs"
        text: qsTr("列出 %1 筆").arg(page.shown.length)
    }

    // ---- 語言總覽:Argus 能檢查哪些語言、每一種檢查到什麼程度 ----
    LanguageBoard {
        visible: page.kind === "langs"
        x: page.side
        z: 20
        anchors.top: search.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: parent.width - page.side * 2
    }

    // ---- 左:分類 ----
    Card {
        id: groupCard
        x: page.side
        anchors.top: search.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: 210
        title: qsTr("分類")

        ListView {
            anchors.fill: parent
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: [{ "name": "", "count": page.all.filter(page.kindMatches).length }].concat(page.groups)
            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: groupRow.modelData.name === "" ? qsTr("全部") : groupRow.modelData.name
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, groupRow, null, -1) }
                id: groupRow
                required property var modelData
                readonly property bool on: page.group === modelData.name
                width: ListView.view.width
                height: 34
                hoverEnabled: true
                onClicked: page.group = modelData.name
                background: Rectangle {
                    radius: Constants.radius
                    color: groupRow.on ? Constants.tint(Constants.primary, 0.16) : groupRow.hovered ? Constants.hover : "transparent"
                    border.width: groupRow.visualFocus ? 2 : 0
                    border.color: Constants.focus
                }
                contentItem: Item {
                    Txt {
                        x: 10
                        width: parent.width - 54
                        anchors.verticalCenter: parent.verticalCenter
                        elide: Text.ElideRight
                        text: groupRow.modelData.name === "" ? qsTr("全部") : groupRow.modelData.name
                        font.weight: groupRow.on ? Font.Bold : Font.Normal
                        font.pixelSize: Constants.sizeSmall
                    }
                    Txt {
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        text: groupRow.modelData.count
                        color: Constants.inkFaint
                        font.family: Constants.numberFamily
                        font.pixelSize: Constants.sizeSmall
                    }
                }
            }
        }
    }

    // ---- 中:清單 ----
    Card {
        id: listCard
        anchors.left: groupCard.right
        anchors.leftMargin: Constants.gutter
        anchors.top: groupCard.top
        anchors.bottom: groupCard.bottom
        width: Math.round((parent.width - page.side * 2 - groupCard.width - Constants.gutter * 2) * 0.46)
        title: qsTr("檢測方法")

        Txt {
            anchors.centerIn: parent
            visible: page.shown.length === 0
            muted: true
            text: qsTr("沒有符合的檢測方法。換個關鍵字或分類試試。")
        }
        ListView {
            anchors.fill: parent
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: page.shown
            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: entryRow.modelData.title
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, entryRow, null, -1) }
                id: entryRow
                required property var modelData
                readonly property bool on: page.picked !== null && page.picked.id === modelData.id
                width: ListView.view.width
                height: 58
                hoverEnabled: true
                onClicked: page.pickedId = modelData.id
                background: Rectangle {
                    radius: Constants.radius
                    color: entryRow.on ? Constants.tint(Constants.primary, 0.14) : entryRow.hovered ? Constants.hover : "transparent"
                    border.width: entryRow.visualFocus ? 2 : 0
                    border.color: Constants.focus
                }
                contentItem: Item {
                    Rectangle {
                        x: 4
                        anchors.verticalCenter: parent.verticalCenter
                        width: 3; height: 34; radius: 1.5
                        color: page.tone(entryRow.modelData)
                    }
                    Txt {
                        id: entryTitle
                        x: 16; y: 8
                        width: parent.width - 26 - statusTag.width
                        elide: Text.ElideRight
                        text: entryRow.modelData.title
                        font.weight: Font.DemiBold
                        color: entryRow.modelData.kind === "rejected" ? Constants.inkMuted : Constants.ink
                    }
                    Txt {
                        x: 16; y: 32
                        width: parent.width - 26
                        elide: Text.ElideRight
                        text: Constants.tx(entryRow.modelData.kindLabel) + " · " + entryRow.modelData.what
                        color: Constants.inkFaint
                        font.pixelSize: Constants.sizeTiny
                    }
                    Txt {
                        id: statusTag
                        anchors.right: parent.right
                        anchors.rightMargin: 8
                        y: 9
                        visible: entryRow.modelData.status !== "adopted"
                        text: visible ? entryRow.modelData.statusLabel : ""
                        color: page.statusTone(entryRow.modelData.status)
                        font.pixelSize: Constants.sizeTiny
                    }
                }
            }
        }
    }

    // ---- 右:內容 ----
    Card {
        id: detailCard
        anchors.left: listCard.right
        anchors.leftMargin: Constants.gutter
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: groupCard.top
        anchors.bottom: groupCard.bottom
        title: page.picked !== null ? page.picked.title : qsTr("內容")
        note: page.picked !== null ? page.picked.id : ""

        Flickable {
            anchors.fill: parent
            clip: true
            contentHeight: detail.implicitHeight + 12
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            visible: page.picked !== null

            Column {
                id: detail
                width: parent.width - 12
                spacing: 14
                readonly property var e: page.picked || ({})

                Row {
                    spacing: 8
                    Repeater {
                        model: [{ "text": detail.e.kindLabel || "", "tone": page.picked !== null ? page.tone(page.picked) : Constants.ink },
                                { "text": detail.e.statusLabel || "", "tone": page.statusTone(detail.e.status || "") },
                                { "text": (detail.e.severityLabel || "") !== "" ? qsTr("嚴重度:%1").arg(detail.e.severityLabel) : "", "tone": Constants.inkMuted },
                                { "text": detail.e.cwe || "", "tone": Constants.inkMuted },
                                { "text": (detail.e.added || "") !== "" ? qsTr("加入:%1").arg(detail.e.added) : "", "tone": Constants.inkFaint }]
                        delegate: Rectangle {
                            required property var modelData
                            visible: modelData.text !== ""
                            width: tagText.implicitWidth + 18; height: 24; radius: 12
                            color: Constants.tint(modelData.tone, 0.14)
                            Txt { id: tagText; anchors.centerIn: parent; text: parent.modelData.text; color: parent.modelData.tone; font.pixelSize: Constants.sizeTiny }
                        }
                    }
                }
                Repeater {
                    model: [{ "label": detail.e.kind === "practice" ? qsTr("做什麼") : qsTr("找什麼"), "text": detail.e.what || "", "code": false },
                            { "label": detail.e.kind === "practice" ? qsTr("在 Argus 的哪裡") : qsTr("怎麼判斷"), "text": detail.e.how || "", "code": false },
                            { "label": detail.e.kind === "rule" ? qsTr("什麼情況不會報,以及它做不到的事")
                                       : detail.e.kind === "practice" ? qsTr("要不要用 AI") : qsTr("什麼情況不要報"), "text": detail.e.skip || "", "code": false },
                            { "label": qsTr("檢查項目"), "text": detail.e.items || "", "code": false },
                            { "label": qsTr("有問題的寫法"), "text": detail.e.bad || "", "code": true },
                            { "label": qsTr("建議的寫法"), "text": detail.e.good || "", "code": true },
                            { "label": qsTr("規則代號"), "text": (detail.e.rules || []).join(Constants.listSep), "code": false },
                            { "label": qsTr("適用的語言"), "text": detail.e.kind === "rule" ? (detail.e.languages || []).join(Constants.listSep) : "", "code": false },
                            { "label": detail.e.kind === "practice" ? qsTr("來源") : qsTr("誰提的"), "text": detail.e.proposedBy || "", "code": false },
                            { "label": detail.e.kind === "practice" ? qsTr("授權與採用方式") : qsTr("三輪挑戰的結果"), "text": detail.e.review || "", "code": false }]
                    delegate: Column {
                        required property var modelData
                        visible: modelData.text !== ""
                        width: detail.width
                        spacing: 5
                        Txt { text: parent.modelData.label; color: Constants.primary; font.pixelSize: Constants.sizeSmall; font.weight: Font.DemiBold }
                        Rectangle {
                            visible: parent.modelData.code
                            width: parent.width
                            height: codeText.implicitHeight + 20
                            radius: Constants.radius
                            color: Constants.raised
                            Txt {
                                id: codeText
                                x: 12; y: 10
                                width: parent.width - 24
                                wrapMode: Text.WrapAnywhere
                                text: parent.parent.modelData.code ? parent.parent.modelData.text : ""
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeSmall
                                lineHeight: 1.35
                            }
                        }
                        Txt {
                            visible: !parent.modelData.code
                            width: parent.width
                            wrapMode: Text.WordWrap
                            lineHeight: 1.45
                            text: parent.modelData.code ? "" : parent.modelData.text
                        }
                    }
                }
                // 自己新增的:可以納入、停用或刪除
                Row {
                    visible: detail.e.editable === true
                    spacing: 8
                    ActionButton {
                        glyph: Constants.icoCheck
                        visible: detail.e.status !== "adopted"
                        text: qsTr("納入檢測")
                        onClicked: Backend.setKnowledgeStatus(detail.e.id, "adopted")
                    }
                    ActionButton {
                        glyph: Constants.icoStop
                        visible: detail.e.status === "adopted"
                        primary: false
                        text: qsTr("停用")
                        onClicked: Backend.setKnowledgeStatus(detail.e.id, "disabled")
                    }
                    ActionButton {
                        glyph: Constants.icoDelete
                        primary: false
                        text: qsTr("刪除")
                        onClicked: Backend.setKnowledgeStatus(detail.e.id, "delete")
                    }
                }
                Txt {
                    visible: detail.e.kind === "ai" && detail.e.status === "adopted"
                    width: detail.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: qsTr("這個方法已經寫進給 AI 的提示。AI 依它找到的問題,說明的最後會註明(知識庫 %1)。").arg(detail.e.id || "")
                }
            }
        }
    }

    // ---- 新增 ----
    Dialog {
        id: addDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(640, page.width - 80)
        padding: 24
        Overlay.modal: Rectangle { color: Constants.scrim }
        background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }
        contentItem: Column {
            spacing: 12
            Txt { text: qsTr("新增 AI 檢測方法"); font.pixelSize: Constants.sizeTitle; font.weight: Font.Bold }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeSmall
                lineHeight: 1.4
                text: qsTr("新增之後先放在「候選」,不會馬上用在檢測。看過沒問題再按「納入檢測」。寫得越具體,AI 越不會亂報:要找什麼、看到什麼才算、什麼情況不要報。")
            }
            Field { id: addTitle; width: parent.width; placeholderText: qsTr("名稱,例如:刪除資料前沒有確認擁有者") }
            Field { id: addWhat; width: parent.width; placeholderText: qsTr("找什麼:這是什麼問題、會造成什麼後果") }
            Field { id: addHow; width: parent.width; placeholderText: qsTr("怎麼判斷:程式裡要看到什麼才算") }
            Field { id: addSkip; width: parent.width; placeholderText: qsTr("什麼情況不要報(可以不填)") }
            Txt { id: addError; width: parent.width; wrapMode: Text.WordWrap; visible: text !== ""; color: Constants.high; font.pixelSize: Constants.sizeSmall }
            Row {
                spacing: 8
                ActionButton {
                    glyph: Constants.icoAdd
                    text: qsTr("新增到候選")
                    onClicked: {
                        addError.text = Backend.addKnowledgeMethod(addTitle.text, addWhat.text, addHow.text, addSkip.text)
                        if (addError.text === "") {
                            addTitle.clear(); addWhat.clear(); addHow.clear(); addSkip.clear()
                            page.kind = "ai"; page.group = qsTr("自訂")
                            addDialog.close()
                        }
                    }
                }
                ActionButton { glyph: Constants.icoCancel; primary: false; text: qsTr("取消"); onClicked: addDialog.close() }
            }
        }
    }
}
