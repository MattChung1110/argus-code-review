import QtQuick

// 立體圖的「醒著」計時(第 38 代 R5-1):使用者動了(移滑鼠、拖曳、滾輪、點選、搜尋、換排法)就醒著,
// 停手 idleMs 之後睡著。睡著時圖的旋轉、脈動、流動的光點全部停下來,畫面不再一直重畫(原本閒著也每秒畫 50 到 120 格)。
// 用法:IdleWake { id: wake }、alive 加上 && wake.awake、使用者操作時呼叫 wake.poke()。
Timer {
    id: wake

    property bool awake: true
    property int idleMs: 5000
    interval: idleMs
    repeat: false
    onTriggered: awake = false
    function poke() {
        awake = true
        restart()
    }
    // 滑鼠真的移動了才算:圖在轉的時候,Qt 會對停著不動的滑鼠一直送「移到這裡」的事件,不能因此一直醒著
    property point last: Qt.point(-1, -1)
    function pokeAt(p) {
        if (Math.abs(p.x - last.x) + Math.abs(p.y - last.y) < 0.5)
            return
        last = Qt.point(p.x, p.y)
        poke()
    }
    Component.onCompleted: start()
}
