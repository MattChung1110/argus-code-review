.pragma library

// 立體圖上的名稱標籤不要疊在一起(第 38 代 R5-1;資料庫 3D 按「標出全部名稱」時名稱擠成一團看不清楚)。
// rects:[{i, x, y, w, h, prio}](x、y 是左上角,畫面座標)。重要的先放(prio 大的先;一樣大時照清單順序),
// 和已經放好的任何一個重疊(含 gap 的間隔)就不顯示。blocked:一開始就佔住的地方(別的說明文字、按鈕),
// 名稱也不壓在上面(選到的、滑鼠指著的 prio 3 例外)。回傳 {i: true}:要顯示的標籤。
function keep(rects, gap, blocked) {
    var pad = gap === undefined ? 4 : gap
    var order = []
    for (var n = 0; n < rects.length; n++)
        order.push(n)
    order.sort(function (a, b) { return (rects[b].prio || 0) - (rects[a].prio || 0) || a - b })
    var placed = [], shown = {}
    for (var b = 0; b < (blocked || []).length; b++)
        placed.push({ "x": blocked[b].x, "y": blocked[b].y, "w": blocked[b].w, "h": blocked[b].h, "fixed": true })
    for (var k = 0; k < order.length; k++) {
        var r = rects[order[k]], clash = false
        for (var p = 0; p < placed.length; p++) {
            var q = placed[p]
            if (q.fixed && (r.prio || 0) >= 3)
                continue                                   // 選到的、滑鼠指著的:一定顯示
            if (r.x < q.x + q.w + pad && q.x < r.x + r.w + pad && r.y < q.y + q.h + pad && q.y < r.y + r.h + pad) {
                clash = true
                break
            }
        }
        if (!clash) {
            placed.push(r)
            shown[r.i] = true
        }
    }
    return shown
}
