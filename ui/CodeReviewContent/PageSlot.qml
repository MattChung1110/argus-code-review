import QtQuick
import CodeReview
import CodeReviewBackend

// 一個功能頁的位置:第一次打開時才建立(分批建立,畫面不會停住,期間顯示轉圈),之後留著,切回來馬上看得到。
// 換專案時,沒在看的頁先拿掉,下次打開再用新專案的資料建立:大型專案不會因為十幾頁同時更新而卡住。
Loader {
    id: slot

    property Component page
    property bool visited: false
    property bool preload: false            // 先建好(檢測台:開專案時就建立,第一次切過去不會停一下)
    readonly property bool shown: opacity > 0
    readonly property string project: Backend.projectPath

    // 先建好的頁:建好後用透明的方式顯示一下,讓第一次要算的資料與文字先準備好(真的切過去時不會停一下)
    property bool warming: false
    visible: opacity > 0 || warming
    onLoaded: if (preload && !shown) { warming = true; warmTimer.restart() }
    Timer { id: warmTimer; interval: 600; onTriggered: slot.warming = false }
    active: visited || preload
    asynchronous: true
    sourceComponent: page

    // 比較重、又不常一直看的頁(release: true):離開 15 秒後拿掉,記憶體給下一頁用(第 5 代)。
    // 不在切換的那一刻拿掉(那時候畫面還在畫它,立體圖會讓 Qt 崩潰),也不拿掉正在看的頁
    property bool release: false
    Timer {
        id: releaseTimer
        interval: 15000
        onTriggered: if (!slot.shown && !slot.preload) slot.visited = false
    }
    onShownChanged: {
        if (shown) {
            releaseTimer.stop()
            visited = true
        } else if (release && visited) {
            releaseTimer.restart()
        }
    }
    onProjectChanged: if (!shown) visited = false

    LoadingVeil {
        busy: slot.status === Loader.Loading
        expected: 1.2
        text: qsTr("正在打開這一頁…")
    }
}
