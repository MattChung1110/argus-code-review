import QtQuick
import CodeReview

// 報告紙:灰底上的一張白紙,沒有框線。標題是小一號的粗體,內容直接寫在 Card { } 裡。
// quiet: true 時沒有白底,只留標題與內容(用在已經在紙上的小節)。
// 小字說明(note)放得下時排在標題右側;放不下(例如英文比較長、卡片比較窄)時改排在標題下面、在卡片寬度內折行,
// 內容跟著往下移,不會跑出卡片或壓到標題。
Rectangle {
    id: card

    property string title: ""
    property string note: ""          // 標題右側的小字
    property bool quiet: false
    default property alias content: body.data
    readonly property alias body: body
    readonly property real inner: Math.max(0, card.width - (card.quiet ? 0 : Constants.pad * 2))
    // 說明放在標題右側:說明的寬度 + 標題的寬度 + 間隔放得進卡片裡
    readonly property bool noteBeside: card.note === ""
        || noteMetrics.advanceWidth + (card.title !== "" ? heading.implicitWidth + 24 : 0) <= card.inner
    readonly property real noteBelow: card.note !== "" && !card.noteBeside ? noteText.height + 6 : 0

    color: quiet ? "transparent" : Constants.card
    radius: Constants.cardRadius

    Txt {
        id: heading
        objectName: "cardHeading"
        x: card.quiet ? 0 : Constants.pad
        y: card.quiet ? 0 : 20
        visible: card.title !== ""
        text: card.title
        font.pixelSize: Constants.sizeBody
        font.weight: Font.Bold
    }

    TextMetrics {
        id: noteMetrics
        font: noteText.font
        text: card.note
    }

    Txt {
        id: noteText
        objectName: "cardNote"
        x: card.noteBeside ? card.width - (card.quiet ? 0 : Constants.pad) - width : heading.x
        y: card.noteBeside ? heading.y + heading.baselineOffset - baselineOffset
                           : heading.y + (card.title !== "" ? heading.height + 4 : 0)
        width: card.noteBeside ? Math.min(Math.ceil(noteMetrics.advanceWidth) + 1, card.inner) : card.inner
        wrapMode: card.noteBeside ? Text.NoWrap : Text.WordWrap
        visible: card.note !== ""
        text: card.note
        color: Constants.inkFaint
        font.pixelSize: Constants.sizeTiny
        lineHeight: 1.2
    }

    Item {
        id: body
        anchors.fill: parent
        anchors.leftMargin: card.quiet ? 0 : Constants.pad
        anchors.rightMargin: card.quiet ? 0 : Constants.pad
        anchors.topMargin: (card.quiet ? 0 : 20) + (card.title !== "" ? 34 : 0) + card.noteBelow
        anchors.bottomMargin: card.quiet ? 0 : 20
    }
}
