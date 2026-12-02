import QtQuick
import CodeReview

// 報告紙:灰底上的一張白紙,沒有框線。標題是小一號的粗體,內容直接寫在 Card { } 裡。
// quiet: true 時沒有白底,只留標題與內容(用在已經在紙上的小節)。
Rectangle {
    id: card

    property string title: ""
    property string note: ""          // 標題右側的小字
    property bool quiet: false
    default property alias content: body.data
    readonly property alias body: body

    color: quiet ? "transparent" : Constants.card
    radius: Constants.cardRadius

    Txt {
        id: heading
        x: card.quiet ? 0 : Constants.pad
        y: card.quiet ? 0 : 20
        visible: card.title !== ""
        text: card.title
        font.pixelSize: Constants.sizeBody
        font.weight: Font.Bold
    }

    Txt {
        anchors.right: parent.right
        anchors.rightMargin: card.quiet ? 0 : Constants.pad
        anchors.baseline: heading.baseline
        visible: card.note !== ""
        text: card.note
        color: Constants.inkFaint
        font.pixelSize: Constants.sizeTiny
    }

    Item {
        id: body
        anchors.fill: parent
        anchors.leftMargin: card.quiet ? 0 : Constants.pad
        anchors.rightMargin: card.quiet ? 0 : Constants.pad
        anchors.topMargin: (card.quiet ? 0 : 20) + (card.title !== "" ? 34 : 0)
        anchors.bottomMargin: card.quiet ? 0 : 20
    }
}
