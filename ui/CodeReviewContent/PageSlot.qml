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
    property alias releaseDelay: releaseTimer.interval     // 測試用短一點
    Timer {
        id: releaseTimer
        interval: 15000
        onTriggered: slot.releaseWhenBuilt()
    }
    // 還在建立時不拿掉,建好再拿(R10-2):換語言(或資料更新)時,沒在看的頁也會重新翻譯、清單重建(分批建立);
    // 建到一半把整頁拿掉會出「Object or context destroyed during incubation」。離開後 15 秒內換語言就會撞上
    function releaseWhenBuilt() {
        if (slot.status === Loader.Loading || Backend.building())
            retryTimer.restart()
        else if (!slot.shown && !slot.preload) slot.visited = false
    }
    Timer {
        id: retryTimer
        interval: 500
        onTriggered: slot.releaseWhenBuilt()
    }
    // 拿掉之後整理一次 JS 的記憶體(R10-1):頁面讀過的大份資料(圖、清單)轉成的 JS 物件才會真的放掉,
    // 下一頁可以用同一塊記憶體,不用再跟系統要。等一下再整理:拿掉的頁要到下一次事件循環才真的刪掉
    onVisitedChanged: if (!visited) gcTimer.restart()
    Timer {
        id: gcTimer
        interval: 200
        onTriggered: gc()
    }
    onShownChanged: {
        if (shown) {
            releaseTimer.stop()
            retryTimer.stop()
            visited = true
        } else if (release && visited) {
            releaseTimer.restart()
        }
    }
    onProjectChanged: if (!shown) visited = false
    // 立體圖要建立了(R10-1):沒在看的頁不等 15 秒,1 秒後就拿掉(只有 release: true 的頁;預先建好的不拿)。
    // 等 1 秒:切頁的那一格,剛離開的頁(可能也開著立體圖)還在畫,那時候拿掉 Qt 會崩潰(見上面)
    Connections {
        target: Backend
        function onMakeRoom() { if (!slot.shown && slot.release && !slot.preload && slot.visited) roomTimer.restart() }
    }
    Timer {
        id: roomTimer
        interval: 1000
        onTriggered: if (!slot.shown && slot.release && !slot.preload && slot.visited) slot.visited = false
    }

    LoadingVeil {
        busy: slot.status === Loader.Loading
        expected: 1.2
        text: qsTr("正在打開這一頁…")
    }
}
