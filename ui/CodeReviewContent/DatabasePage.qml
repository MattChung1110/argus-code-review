import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 資料庫結構圖:從 .sql、SQLAlchemy 與 Django 模型推出的資料表與外鍵;點一張表看哪些函式讀寫它。
// 兩種看法:平面(每張表的欄位都列出來)與立體(一張表一顆球,看整體的關係)。右上角切換,選取是同一個。
Item {
    id: page

    readonly property int side: Constants.side
    property string mode: "2d"                  // 2d:平面的卡片;3d:立體的球
    readonly property var schema: Backend.schema              // 幾百張資料表時有近 1 MB:只拿一次,下面兩個共用
    readonly property var tables: schema.tables || []
    readonly property var relations: schema.relations || []
    readonly property var picked: Backend.selectedTable
    readonly property bool hasPick: picked !== undefined && picked.name !== undefined

    readonly property int cardW: 250
    readonly property int headH: 40
    readonly property int rowH: 24
    readonly property int maxRows: 9
    readonly property int gapX: 70
    readonly property int gapY: 28
    readonly property int columns: Math.max(1, Math.floor((frame.width - 48 + gapX) / (cardW + gapX)))
    // 每張表的位置:依序放進目前最矮的那一欄
    readonly property var layout: {
        var heights = [], result = {}
        for (var c = 0; c < columns; c++)
            heights.push(0)
        for (var i = 0; i < tables.length; i++) {
            var column = 0
            for (var k = 1; k < columns; k++) {
                if (heights[k] < heights[column])
                    column = k
            }
            var h = headH + Math.min(tables[i].columns.length, maxRows) * rowH + 12
                    + (tables[i].columns.length > maxRows ? rowH : 0)
            result[tables[i].name] = { "x": 24 + column * (cardW + gapX), "y": 24 + heights[column], "h": h }
            heights[column] += h + gapY
        }
        result["__height"] = Math.max.apply(null, heights) + 24
        return result
    }

    onLayoutChanged: wires.requestPaint()
    onPickedChanged: wires.requestPaint()

    // 平面圖的縮放與搜尋(第 37 代,和架構 2D 同一個工具列 MapTools):滾輪或按鈕縮放,搜尋資料表按 Enter 跳過去
    property real zoom: 1
    readonly property real sheetW: 24 + columns * (cardW + gapX) - gapX + 24 + 48     // 右邊留給同一欄繞回來的線
    readonly property real sheetH: layout["__height"] || 0
    property string query: ""
    function setZoom(value) { zoom = Math.max(0.3, Math.min(2.5, value)) }
    function fit() {
        setZoom(Math.min(1, (view.width - 2) / Math.max(sheetW, 1), (view.height - 2) / Math.max(sheetH, 1)))
        view.contentX = 0
        view.contentY = 0
    }
    function hit(name) { return query !== "" && name.toLowerCase().indexOf(query.toLowerCase()) >= 0 }
    function jump() {
        for (var i = 0; i < tables.length; i++) {
            if (hit(tables[i].name)) {
                var spot = layout[tables[i].name]
                Backend.selectTable(tables[i].name)
                view.contentX = Math.max(0, Math.min(Math.max(0, view.contentWidth - view.width), (spot.x + cardW / 2) * zoom - view.width / 2))
                view.contentY = Math.max(0, Math.min(Math.max(0, view.contentHeight - view.height), (spot.y + spot.h / 2) * zoom - view.height / 2))
                return
            }
        }
    }
    onZoomChanged: wires.requestPaint()
    onQueryChanged: wires.requestPaint()

    Txt {
        id: title
        x: page.side
        y: 20
        width: (tools.visible ? tools.x : modePick.x) - x - 16
        elide: Text.ElideRight
        font.pixelSize: Constants.sizeSmall
        muted: true
        text: Constants.plural(qsTr("%1 張資料表,%2 條外鍵。從程式碼推出,沒有連線任何資料庫。").arg(page.tables.length).arg(page.relations.length))
        HoverHandler { id: titleHover }
        ToolTip.visible: titleHover.hovered && truncated
        ToolTip.delay: 400
        ToolTip.text: text
    }

    MapTools {
        id: tools
        objectName: "dbTools"
        visible: page.mode === "2d" && page.tables.length > 0
        anchors.right: modePick.left
        anchors.rightMargin: 12
        anchors.verticalCenter: title.verticalCenter
        compact: page.width < 1300
        zoom: page.zoom
        placeholder: qsTr("搜尋資料表,按 Enter 跳過去")
        onQueryChanged: page.query = query
        onZoomRequested: function (value) { page.setZoom(value) }
        onFitRequested: page.fit()
        onJumpRequested: page.jump()
    }

    Segmented {
        id: modePick
        visible: page.tables.length > 0
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.verticalCenter: title.verticalCenter
        segmentWidth: 76
        options: [{ "key": "2d", "label": qsTr("平面") }, { "key": "3d", "label": qsTr("立體") }]
        value: page.mode
        onChosen: function (key) { page.mode = key }
    }

    Rectangle {
        id: frame
        anchors.left: parent.left
        anchors.leftMargin: page.side
        anchors.top: title.bottom
        anchors.topMargin: 16
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        anchors.right: panel.left
        anchors.rightMargin: Constants.gutter
        color: Constants.card
        radius: Constants.cardRadius
        clip: true

        Txt {
            anchors.centerIn: parent
            width: Math.min(460, parent.width - 48)
            visible: page.tables.length === 0
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            muted: true
            lineHeight: 1.45
            text: qsTr("這個專案裡找不到資料表定義。\n支援的來源:.sql 檔的 CREATE TABLE、SQLAlchemy 模型、Django 模型。資料表寫在別的地方的話,可以把建表的 .sql 檔放進專案再檢測一次。")
        }

        // 立體:換過來時淡入並從稍微遠一點的地方靠近,換回平面時淡出。
        // 換到立體才建立(立體場景佔一百多 MB 記憶體;只看平面的人不用付)。
        // 換回平面、或離開這一頁時,淡出之後就拿掉整個場景,記憶體還給下一頁(R5-1;原本建過就一直留著)
        Loader {
            id: solidSlot
            objectName: "schemaSolid"
            anchors.fill: parent
            property bool wanted: false
            readonly property bool shown: page.mode === "3d" && page.tables.length > 0
            onShownChanged: if (shown) { dropSolid.stop(); wanted = true } else dropSolid.restart()
            Timer {
                id: dropSolid
                interval: Constants.swap + 400                 // 等淡出畫完
                onTriggered: if (!solidSlot.shown) solidSlot.wanted = false
            }
            active: wanted && page.visible
            // 拿掉立體場景之後整理記憶體(R5-1):JavaScript 的垃圾回收與繪圖快取,實測可以還給系統約 100 MB;
            // 不整理的話,換回平面之後記憶體一點都沒少
            onActiveChanged: if (!active) Backend.tidyMemory(true); else Backend.makeRoomFor3d()
            sourceComponent: SchemaGraph3D {
                id: solid
                visible: opacity > 0.01
                opacity: solidSlot.shown ? 1 : 0
                zoom: solidSlot.shown ? 1 : 1.25
                Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.swap } }
                Behavior on zoom { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.travel; easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve } }
                tables: page.tables
                relations: page.relations
                picked: page.hasPick ? page.picked.name : ""
                onChosen: function (name) { Backend.selectTable(name) }
            }
        }

        Flickable {
            id: view
            anchors.fill: parent
            anchors.margins: 1
            visible: opacity > 0.01
            opacity: page.mode === "2d" ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.swap } }
            clip: true
            contentWidth: Math.max(width, page.sheetW * page.zoom)
            contentHeight: Math.max(height, page.sheetH * page.zoom)
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            ScrollBar.horizontal: ScrollBar {}

            // 滾輪縮放,游標指的地方不動(和架構 2D 一樣)
            WheelHandler {
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel: function (event) {
                    var before = page.zoom
                    page.setZoom(page.zoom * (event.angleDelta.y > 0 ? 1.12 : 1 / 1.12))
                    var k = page.zoom / before
                    view.contentX = Math.max(0, Math.min(Math.max(0, view.contentWidth - view.width),
                                                         (view.contentX + point.position.x) * k - point.position.x))
                    view.contentY = Math.max(0, Math.min(Math.max(0, view.contentHeight - view.height),
                                                         (view.contentY + point.position.y) * k - point.position.y))
                }
            }

          Item {
            id: sheet
            objectName: "schemaSheet"
            width: Math.max(page.sheetW, view.width / page.zoom)
            height: Math.max(page.sheetH, view.height / page.zoom)
            scale: page.zoom
            transformOrigin: Item.TopLeft

            Canvas {
                id: wires
                // 只畫看得到的那一塊(加一點邊),不是整張:資料表很多時整張圖會非常高。
                // 畫布用螢幕上的像素大小(和資料流圖一樣):縮小時不會開出好幾倍大的點陣圖
                readonly property real sheetX: Math.max(0, view.contentX / page.zoom - 40)
                readonly property real sheetY: Math.max(0, view.contentY / page.zoom - 40)
                x: sheetX
                y: sheetY
                scale: 1 / page.zoom
                transformOrigin: Item.TopLeft
                width: Math.ceil(Math.max(0, Math.min(sheet.width - sheetX, view.width / page.zoom + 80)) * page.zoom)
                height: Math.ceil(Math.max(0, Math.min(sheet.height - sheetY, view.height / page.zoom + 80)) * page.zoom)
                onXChanged: requestPaint()
                onYChanged: requestPaint()
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onScaleChanged: requestPaint()
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.reset()
                    ctx.scale(page.zoom, page.zoom)
                    ctx.translate(-sheetX, -sheetY)
                    for (var i = 0; i < page.relations.length; i++) {
                        var r = page.relations[i]
                        var a = page.layout[r.from], b = page.layout[r.to]
                        if (!a || !b)
                            continue
                        var lit = page.hasPick && (page.picked.name === r.from || page.picked.name === r.to)
                        ctx.strokeStyle = lit ? Constants.primary : Constants.inkFaint
                        ctx.fillStyle = ctx.strokeStyle
                        ctx.globalAlpha = lit ? 1 : 0.6
                        ctx.lineWidth = lit ? 2 : 1.3
                        var leftToRight = a.x <= b.x
                        var x1 = leftToRight ? a.x + page.cardW : a.x
                        var x2 = leftToRight ? b.x : b.x + page.cardW
                        if (a.x === b.x) {            // 同一欄:都從右邊繞
                            x1 = a.x + page.cardW
                            x2 = b.x + page.cardW
                        }
                        var y1 = a.y + page.headH / 2, y2 = b.y + page.headH / 2
                        var bend = a.x === b.x ? 40 : (x2 - x1) / 2
                        ctx.beginPath()
                        ctx.moveTo(x1, y1)
                        if (a.x === b.x)
                            ctx.bezierCurveTo(x1 + bend, y1, x2 + bend, y2, x2, y2)
                        else
                            ctx.bezierCurveTo(x1 + bend, y1, x2 - bend, y2, x2, y2)
                        ctx.stroke()
                        ctx.beginPath()
                        ctx.arc(x2, y2, 4, 0, 2 * Math.PI)
                        ctx.fill()
                    }
                    ctx.globalAlpha = 1
                }
            }

            Repeater {
                model: page.tables
                delegate: AbstractButton {
                    Accessible.role: Accessible.ListItem
                    Accessible.name: card.modelData.name
                    id: card
                    required property var modelData
                    readonly property var spot: page.layout[modelData.name] || { "x": 0, "y": 0, "h": 80 }
                    readonly property bool isPicked: page.hasPick && page.picked.name === modelData.name

                    x: spot.x
                    y: spot.y
                    width: page.cardW
                    height: spot.h
                    hoverEnabled: true
                    // 看得到的範圍(上下多 400 像素)裡的資料表才畫出外框、欄位與文字:大型專案有一百多張表、
                    // 全部畫出來要三千多個元件;卡片本身(可以 Tab、可以點)一直都在
                    readonly property bool shown: ((y + height) * page.zoom >= view.contentY - 400
                                                   && y * page.zoom <= view.contentY + view.height + 400)
                                                  || activeFocus || isPicked
                    readonly property bool found: page.hit(modelData.name)

                    background: Loader {
                      active: card.shown
                      sourceComponent: Rectangle {
                        radius: 10
                        color: Constants.raised
                        border.width: card.isPicked || card.visualFocus || card.found ? 2 : 1
                        border.color: card.isPicked || card.found ? Constants.primary
                                    : card.visualFocus ? Constants.focus
                                    : !card.modelData.hasPk ? Constants.tint(Constants.medium, 0.7) : Constants.line
                        Rectangle {
                            width: parent.width - 2
                            x: 1; y: 1
                            height: page.headH - 1
                            radius: 9
                            color: card.hovered || card.isPicked ? Constants.hover : Constants.tint(Constants.primary, 0.10)
                        }
                      }
                    }
                    contentItem: Loader {
                      active: card.shown
                      sourceComponent: Item {
                        Txt {
                            x: 12
                            y: 10
                            width: parent.width - 24 - (noPk.visible ? noPk.width + 6 : 0)
                            text: card.modelData.name
                            elide: Text.ElideRight
                            font.family: Constants.codeFamily
                            font.weight: Font.DemiBold
                        }
                        Txt {
                            id: noPk
                            visible: !card.modelData.hasPk
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            y: 12
                            text: qsTr("沒有主鍵")
                            font.pixelSize: 11
                            color: Constants.medium
                        }
                        Column {
                            x: 12
                            y: page.headH + 4
                            width: parent.width - 24
                            Repeater {
                                model: card.modelData.columns.slice(0, page.maxRows)
                                delegate: Item {
                                    required property var modelData
                                    width: parent.width
                                    height: page.rowH
                                    Icon {
                                        id: keyIcon
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: 14
                                        glyph: modelData.pk ? Constants.icoKey : modelData.fk ? Constants.icoLink : ""
                                        size: 11
                                        color: modelData.pk ? Constants.medium : Constants.primary
                                    }
                                    Txt {
                                        anchors.left: keyIcon.right
                                        anchors.leftMargin: 6
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: parent.width - 20 - kind.width - 6
                                        text: modelData.name
                                        elide: Text.ElideRight
                                        font.family: Constants.codeFamily
                                        font.pixelSize: Constants.sizeTiny
                                    }
                                    Txt {
                                        id: kind
                                        anchors.right: parent.right
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.fk ? modelData.fk : modelData.type
                                        font.pixelSize: 11
                                        color: modelData.fk ? Constants.primary : Constants.inkFaint
                                    }
                                }
                            }
                            Txt {
                                visible: card.modelData.columns.length > page.maxRows
                                height: page.rowH
                                verticalAlignment: Text.AlignVCenter
                                text: Constants.plural(qsTr("還有 %1 個欄位").arg(card.modelData.columns.length - page.maxRows))
                                muted: true
                                font.pixelSize: 11
                            }
                        }
                      }
                    }
                    onClicked: Backend.selectTable(modelData.name)
                }
            }
          }
        }
    }

    Card {
        id: panel
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: frame.top
        anchors.bottom: frame.bottom
        width: 340
        title: page.hasPick ? page.picked.name : qsTr("資料表資訊")
        note: page.hasPick ? page.picked.source : ""

        Txt {
            visible: !page.hasPick
            width: parent.width
            wrapMode: Text.WordWrap
            muted: true
            lineHeight: 1.45
            text: qsTr("點一張資料表,看它的欄位,以及哪些函式讀取或寫入它。")
        }

        Flickable {
            anchors.fill: parent
            visible: page.hasPick
            clip: true
            contentHeight: info.height
            boundsBehavior: Flickable.StopAtBounds

            Column {
                id: info
                width: parent.width
                spacing: 14

                Txt {
                    width: parent.width
                    text: page.hasPick ? page.picked.path + ":" + page.picked.line : ""
                    elide: Text.ElideMiddle
                    muted: true
                    font.family: Constants.codeFamily
                    font.pixelSize: Constants.sizeTiny
                }

                Repeater {
                    model: page.hasPick ? [
                        { "label": qsTr("讀取它的函式"), "items": page.picked.readers, "none": qsTr("沒有找到用原生 SQL 讀取它的函式。") },
                        { "label": qsTr("寫入它的函式"), "items": page.picked.writers, "none": qsTr("沒有找到用原生 SQL 寫入它的函式。") }
                    ] : []
                    delegate: Column {
                        id: group
                        required property var modelData
                        width: info.width
                        spacing: 4
                        Txt {
                            text: group.modelData.label
                            font.pixelSize: Constants.sizeSmall
                            font.weight: Font.DemiBold
                            color: Constants.primary
                        }
                        Txt {
                            visible: group.modelData.items.length === 0
                            width: parent.width
                            wrapMode: Text.WordWrap
                            text: group.modelData.none
                            muted: true
                            font.pixelSize: Constants.sizeSmall
                        }
                        Repeater {
                            model: group.modelData.items
                            delegate: Txt {
                                required property string modelData
                                width: group.width
                                leftPadding: 6
                                height: 24
                                verticalAlignment: Text.AlignVCenter
                                text: modelData
                                elide: Text.ElideMiddle
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeSmall
                            }
                        }
                    }
                }

                Txt {
                    text: qsTr("全部欄位")
                    font.pixelSize: Constants.sizeSmall
                    font.weight: Font.DemiBold
                    color: Constants.primary
                }
                Repeater {
                    model: page.hasPick ? page.picked.columns : []
                    delegate: Item {
                        required property var modelData
                        width: info.width
                        height: 26
                        Txt {
                            x: 6
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width * 0.5
                            text: modelData.name
                            elide: Text.ElideRight
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeSmall
                        }
                        Txt {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: (modelData.pk ? qsTr("主鍵 ") : "") + (modelData.fk ? qsTr("外鍵 → ") + modelData.fk + " " : "")
                                  + (!modelData.pk && !modelData.fk ? modelData.type + " " : "")
                                  + (modelData.fk && !modelData.indexed ? qsTr("(沒有索引)") : "")
                            font.pixelSize: Constants.sizeTiny
                            color: modelData.fk && !modelData.indexed ? Constants.medium : Constants.inkMuted
                        }
                    }
                }

                ActionButton {
                    objectName: "tableFileIssues"
                    glyph: Constants.icoTabFindings
                    width: parent.width
                    wrap: true                  // 英文比較長:折成兩行,不切掉(第 37 代)
                    primary: false
                    text: qsTr("看定義這張表的檔案有哪些問題")
                    onClicked: Backend.showFile(page.picked.path)
                }
            }
        }
    }
}
