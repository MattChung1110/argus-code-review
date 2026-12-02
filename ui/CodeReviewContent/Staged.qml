import QtQuick

// 大量的項目分批建立:每一格畫面只多建立 batch 個,畫面不會因為一次建立幾百個項目而停住。
// source 是陣列;model 給 Repeater 用,每一筆只有 i(在 source 裡的位置)。建立期間 busy 是 true。
Item {
    id: staged

    property var source: []
    property int batch: 30
    readonly property alias model: list
    readonly property bool busy: filler.running
    readonly property real progress: source.length > 0 ? list.count / source.length : 1

    ListModel { id: list }

    onSourceChanged: {
        filler.stop()
        list.clear()
        if (source && source.length > 0)
            filler.start()
    }

    Timer {
        id: filler
        interval: 16
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            var total = staged.source ? staged.source.length : 0
            var upto = Math.min(total, list.count + staged.batch)
            for (var i = list.count; i < upto; i++)
                list.append({ "i": i })
            if (upto >= total)
                stop()
        }
    }
}
