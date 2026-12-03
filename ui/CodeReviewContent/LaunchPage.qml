import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 檢測台:開始一次檢測。版面像一台儀器:
//   最上面一排:要檢查哪裡(全專案、指定範圍、只檢查異動,各附檔案數)與建議,一排就好,不佔高度。
//   左邊(主角):範圍圖,佔滿剩下的空間。三種看法:檔案分層(以檔案為單位,依匯入關係分層)、模組、3D。
//                只檢查異動時,右側多一欄異動的檔案。
//   右邊(固定寬):檢測方式、這種方式會做什麼、選項、開始前的檢查,最下面是開始的按鈕。
Item {
    id: page

    readonly property int side: Constants.side
    readonly property int rail: 380
    readonly property var scope: Backend.scanScope
    // 先選哪一種方式由後端決定:自己點過的優先;沒點過用專案的預設,但 AI 不能用時改選快速(不預選要 AI 的方式)
    readonly property string mode: Backend.launchMode || "quick"
    readonly property var modes: [
        { "key": "quick", "name": qsTr("快速"), "lead": qsTr("只讀檔案:規則與結構分析。不執行程式,不用 AI。"), "time": qsTr("通常一分鐘內"),
          "has": [true, false, false, false, false] },
        { "key": "dynamic", "name": qsTr("實測"), "lead": qsTr("快速的全部,加上在副本上實際執行函式,和上次的結果比。"), "time": qsTr("第一次多幾分鐘"),
          "has": [true, true, false, false, false] },
        { "key": "standard", "name": qsTr("標準"), "lead": qsTr("實測的全部,加上 AI 逐檔審查,改過的行逐行看。"), "time": qsTr("每個檔案 10 到 30 秒"),
          "has": [true, true, true, false, false] },
        { "key": "deep", "name": qsTr("深度"), "lead": qsTr("標準的全部,加上跨檔案分析與反方審查。"), "time": qsTr("約標準的兩倍"),
          "has": [true, true, true, true, false] },
        { "key": "full", "name": qsTr("完整"), "lead": qsTr("深度的全部,AI 再替函式設計模擬資料、檢查身分與權限。"), "time": qsTr("最久"),
          "has": [true, true, true, true, true] }
    ]
    readonly property var features: [qsTr("規則、資料流、資料庫、架構"), qsTr("實際執行:行為基準與測試"), qsTr("AI 逐檔審查與摘要"),
                                      qsTr("跨檔案分析與反方審查"), qsTr("AI 設計模擬資料、檢查權限")]
    // 每一項的詳細說明(滑鼠指著標籤時顯示)
    readonly property var featureTips: [
        qsTr("只讀檔案,不執行程式,也不用 AI:\n"
             + "• 規則:語法錯誤、未定義的名稱、常見的安全問題(SQL 注入、寫死的密碼、危險的函式)、複雜度太高、過長的函式\n"
             + "• 資料流:使用者給的資料一路追到資料庫、指令或檔案,中間有沒有檢查\n"
             + "• 資料庫:資料表結構、缺少的索引、遷移檔裡危險的寫法\n"
             + "• 架構:模組之間的依賴、循環匯入、哪些檔案被很多地方用到\n"
             + "• 另外:套件的已知漏洞與授權條款、設定檔(Docker、CI)的問題"),
        qsTr("在專案的複本上真的執行(原本的專案不會被改):\n"
             + "• 行為基準:每個函式用固定的幾組模擬資料執行,記下結果;下次檢測時結果不一樣,就表示行為變了\n"
             + "• 壓力:把資料放大到幾千筆,找出變慢很多或記憶體用完的函式\n"
             + "• 專案自己的測試(有開的話):跑一次,記下失敗的\n"
             + "執行時資料庫、網路、刪檔都換成假的,只記錄不真的做。"),
        qsTr("把每個檔案交給 AI 看(Claude 或本機的 Ollama):\n"
             + "• 找規則抓不到的問題:邏輯錯誤、例外沒處理、邊界情況、命名與實作不一致\n"
             + "• 上一次之後改過的行逐行看,說明改了什麼、有沒有改壞\n"
             + "• 每個問題附上原因與建議的改法,並寫一段整體摘要\n"
             + "沒改過的檔案沿用上一次的 AI 結果,不重複花費。"),
        qsTr("AI 看完單一檔案之後再往外看:\n"
             + "• 跨檔案:把呼叫它的、它呼叫的檔案一起給 AI,找跨檔案才看得出來的問題(參數意思不一致、漏掉的檢查)\n"
             + "• 反方審查:另一次 AI 專門挑前面的結論,把站不住腳的問題挑出來,減少誤報"),
        qsTr("最徹底,也最花時間與費用:\n"
             + "• AI 讀函式的程式碼,替它設計更容易出錯的模擬資料(空值、極端值、奇怪的格式),再實際執行\n"
             + "• 檢查身分與權限:找出沒有驗證就能呼叫的功能、可以看到別人資料的地方")
    ]
    readonly property var current: modes.filter(function (m) { return m.key === page.mode })[0] || modes[2]
    readonly property var plan: Backend.modePlans[page.mode] || ({ "total": 0, "ran": 0, "na": 0, "notrun": 0 })
    readonly property var advice: Backend.launchAdvice
    readonly property var checks: visible ? Backend.launchChecks(page.mode) : []
    property string view: "layers"                  // layers(檔案分層)、modules(模組)、3d
    property string solidKind: "module"             // 3D 畫模組還是檔案
    property string focusFile: ""                   // 搜尋或點選到的檔案(下面的資訊卡)
    property var focusHit: null                     // 這個檔案的資訊:{path, name, folder, picked, uses, usedBy}
    property string labelMode: "scope"
    property string changeFilter: "all"
    Shortcut {
        sequences: [StandardKey.Find]
        enabled: page.visible
        onActivated: { search.forceActiveFocus(); search.selectAll() }
    }
    onVisibleChanged: if (visible) Backend.refreshTools()

    // 模組圖換成分層圖用的格式:狀態和檔案一樣(改過、這次要檢查、相關、上下游)
    function moduleLayers(shape) {
        var nodes = (shape.nodes || []).map(function (n) {
            return { "key": n.key, "path": n.key, "name": n.key.split("/").slice(-2).join("/"),
                     "layer": n.layer || 0, "row": n.row || 0, "severe": n.severe,
                     "state": n.changed > 0 ? "changed" : n.selected ? "scope" : n.viaRelated ? "related" : "context",
                     "tip": n.key + "\n" + Constants.plural(qsTr("%1 個檔案").arg(n.files)) + (n.open > 0 ? Constants.plural(qsTr(",%1 個問題").arg(n.open)) : "")
                            + (n.why ? "\n" + n.why : "") }
        })
        return { "nodes": nodes, "edges": shape.edges || [], "layers": shape.layers || 0, "hidden": shape.hidden || 0 }
    }
    function fileSolid(shape) {
        var nodes = shape.nodes || [], count = {}, layers = Math.max(1, shape.layers || 1), tallest = 1
        nodes.forEach(function (n) { count[n.layer] = (count[n.layer] || 0) + 1; tallest = Math.max(tallest, count[n.layer]) })
        var golden = Math.PI * (3 - Math.sqrt(5))
        return { "edges": shape.edges || [], "hidden": shape.hidden || 0, "nodes": nodes.map(function (n) {
            // 圓盤比模組的大一點(檔案多):半徑放大 1.3 倍,球之間才有空隙
            var c = count[n.layer], r = 1.3 * Math.sqrt(c) / Math.sqrt(tallest) * Math.sqrt((n.row + 0.5) / c), a = n.row * golden
            return { "key": n.path, "px": layers > 1 ? n.layer / (layers - 1) * 2 - 1 : 0, "py": r * Math.cos(a), "pz": r * Math.sin(a),
                     "selected": n.state === "scope" || n.state === "changed" || n.state === "added", "viaRelated": n.state === "related",
                     "changed": n.state === "changed" || n.state === "added" ? 1 : 0, "severe": 0, "files": 1, "open": 0,
                     "label": n.picked === true,
                     "tip": n.path + "\n" + (n.picked ? qsTr("你點選要檢查的") : n.state === "context" ? qsTr("上下游(沿用上一次)") : qsTr("這次要檢查")) }
        }) }
    }
    function locateFile(path) {
        var hits = Backend.searchScopeFiles(path)
        page.focusHit = hits.filter(function (h) { return h.path === path })[0] || null
        page.focusFile = path
        if (page.view === "3d" || page.view === "modules")
            page.view = "layers"
        if (!fileLayers.locate(path) && page.scope.kind === "modules" && page.focusHit && !page.focusHit.picked)
            Backend.toggleScanFile(path)                 // 圖上沒畫出來(檔案太多):先加入,畫出來之後再捲過去
    }
    function share() {
        return page.scope.kind === "full" || page.scope.total <= 0 ? 1 : Math.max(0.03, page.scope.files / page.scope.total)
    }
    function cost(key) {
        if (key === "quick" || key === "dynamic")
            return qsTr("沒有費用")
        if (Backend.provider !== "claude")
            return qsTr("本機 AI,沒有費用")
        if (Backend.previewCost <= 0)
            return qsTr("費用依檔案數")
        return qsTr("最多 US$%1").arg((Backend.previewCost * share() * (key === "full" ? 2.8 : key === "deep" ? 2.2 : 1)).toFixed(2))
    }
    // 這一種方式大約要多久:全專案的預估乘上這次檢查的檔案比例
    function estimate(key) {
        var row = (Backend.scanEstimates || []).filter(function (r) { return r.mode === key })[0]
        if (!row || row.seconds <= 0)
            return ""
        var s = Math.max(5, Math.round(row.seconds * share()))
        return s < 60 ? Constants.plural(qsTr("約 %1 秒").arg(s)) : s < 3600 ? Constants.plural(qsTr("約 %1 分鐘").arg(Math.round(s / 60)))
             : qsTr("約 %1 小時 %2 分").arg(Math.floor(s / 3600)).arg(Math.round((s % 3600) / 60))
    }

    // ================= 第一排:標題、要檢查哪裡、建議 =================
    Txt {
        id: title
        x: page.side
        y: 16
        text: qsTr("檢測台")
        font.pixelSize: Constants.sizeTitle + 2
        font.weight: Font.Bold
    }
    Txt {
        anchors.left: title.right
        anchors.leftMargin: 14
        anchors.baseline: title.baseline
        anchors.right: parent.right
        anchors.rightMargin: page.side
        elide: Text.ElideRight
        muted: true
        font.pixelSize: Constants.sizeSmall
        text: Backend.previewBusy ? qsTr("正在計算專案大小…")
            : Backend.previewFiles > 0
              ? Constants.plural(qsTr("%1 個程式檔 · %2 行").arg(Backend.previewFiles).arg(Number(Backend.previewLines).toLocaleString(Qt.locale("zh_TW"), "f", 0)))
                + (Backend.hasResults ? qsTr(" · 上一次:%1").arg(Backend.lastScanTitle) : "")
                + qsTr(" · 不會修改你的程式,實測以上在副本上執行")
              : qsTr("這個資料夾裡找不到支援的程式檔。請確認選的是程式碼的資料夾,或到「專案設定」檢查排除的資料夾。")
    }

    // 要檢查哪裡:三段的切換,選到的那一段底下有一塊亮的底與一條亮線,換的時候滑過去
    Rectangle {
        id: scopes
        x: page.side
        anchors.top: title.bottom
        anchors.topMargin: 12
        // 每一段的寬度跟著頁面(右邊留給建議);字比一段長時(德文、法文)用 … 收起來,滑過去看完整的名稱(R7-1)
        readonly property int segment: Math.max(150, Math.min(220, Math.floor((page.width - page.side * 2 - 8 - 260) / 4)))
        readonly property var options: [
            { "key": "full", "name": qsTr("全專案"), "glyph": Constants.icoAll, "tip": qsTr("每個檔案都檢查一次。第一次、改了很多、或規則更新之後用。") },
            { "key": "modules", "name": qsTr("指定範圍"), "glyph": Constants.icoTabArchitecture, "tip": qsTr("自己挑要檢查的模組,可以連同和它有關的模組。其他沿用上一次的結果。") },
            { "key": "changed", "name": qsTr("只檢查異動"), "glyph": Constants.icoSwap, "tip": qsTr("和上一次檢測比,只檢查改過、新增的檔案,以及匯入了它們的檔案。") },
            { "key": "branch", "name": qsTr("這個分支"), "glyph": Constants.icoBranch, "tip": qsTr("用 git 比:這個分支(含還沒提交的修改)相對 main 或 master 改了的檔案,也就是這次 PR 會帶進去的。") }
        ]
        readonly property int current: page.scope.kind === "modules" ? 1 : page.scope.kind === "changed" ? 2
                                       : page.scope.kind === "branch" ? 3 : 0
        // 鍵盤:左右鍵換到前一個、下一個可以用的範圍(還不能用的跳過),焦點跟著移
        function step(from, delta) {
            for (var i = from + delta; i >= 0 && i < options.length; i += delta) {
                var target = scopeTabs.itemAt(i)
                if (target && target.enabled) {
                    Backend.setScanScopeKind(options[i].key)
                    target.forceActiveFocus(Qt.TabFocusReason)
                    return
                }
            }
        }
        width: options.length * segment + 8
        height: 50
        radius: 25
        color: Constants.track
        border.width: 1
        border.color: Constants.line

        // 滑動的那一塊
        Rectangle {
            id: thumb
            x: 4 + scopes.current * scopes.segment
            y: 4
            width: scopes.segment
            height: parent.height - 8
            radius: height / 2
            color: Constants.primarySoft
            border.width: 1
            border.color: Constants.alpha(Constants.primary, 0.55)
            Behavior on x {
                NumberAnimation {
                    duration: Backend.reduceMotion ? 0 : Constants.travel
                    easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
                }
            }
            Rectangle {                                    // 底下一條亮線
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 3
                width: parent.width * 0.42
                height: 2
                radius: 1
                color: Constants.primary
            }
        }
        Repeater {
            id: scopeTabs
            model: scopes.options
            delegate: AbstractButton {
                id: tab
                objectName: "scopeTab_" + modelData.key
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.name
                Accessible.checkable: true
                Accessible.checked: tab.active
                Keys.onLeftPressed: scopes.step(tab.index, -1)
                Keys.onRightPressed: scopes.step(tab.index, 1)
                Keys.onReturnPressed: tab.clicked()
                Keys.onEnterPressed: tab.clicked()
                required property var modelData
                required property int index
                readonly property bool active: scopes.current === index
                readonly property bool usable: modelData.key === "full" || modelData.key === "branch" || page.scope.available
                x: 4 + index * scopes.segment
                y: 4
                width: scopes.segment
                height: scopes.height - 8
                enabled: usable
                hoverEnabled: true
                onClicked: Backend.setScanScopeKind(modelData.key)
                ToolTip.visible: hovered
                ToolTip.delay: 500
                ToolTip.text: (scopeName.truncated || scopeHint.truncated ? modelData.name + "\n" : "")
                              + (usable ? modelData.tip : qsTr("要先做過一次全專案檢查。"))
                background: Rectangle {
                    radius: height / 2
                    color: !tab.active && tab.hovered ? Constants.hover : "transparent"
                    border.width: tab.visualFocus ? 2 : 0
                    border.color: Constants.focus
                }
                contentItem: Item {
                    opacity: tab.usable ? 1 : 0.4
                    Row {
                        anchors.centerIn: parent
                        spacing: 8
                        Icon {
                            anchors.verticalCenter: parent.verticalCenter
                            glyph: tab.modelData.glyph
                            size: 16
                            color: tab.active ? Constants.primary : Constants.inkMuted
                        }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 0
                            width: Math.min(Math.max(scopeName.implicitWidth, scopeHint.implicitWidth), tab.width - 24 - 16 - 8)
                            Txt {
                                id: scopeName
                                width: parent.width
                                elide: Text.ElideRight
                                text: tab.modelData.name
                                font.weight: tab.active ? Font.Bold : Font.Normal
                                color: tab.active ? Constants.primaryStrong : Constants.ink
                            }
                            Txt {
                                id: scopeHint
                                width: parent.width
                                elide: Text.ElideRight
                                text: tab.index === 0 ? Constants.plural(qsTr("%1 個檔案").arg(page.scope.total))
                                    : tab.active ? Constants.plural(qsTr("%1 個檔案").arg(page.scope.files))
                                    : tab.index === 2 && (page.advice.kind || "") === "changed" ? qsTr("建議")
                                    : tab.index === 1 ? qsTr("自己挑模組") : qsTr("和上一次比")
                                font.pixelSize: Constants.sizeTiny
                                color: tab.active ? Constants.primary : Constants.inkFaint
                            }
                        }
                    }
                }
            }
        }
    }
    // 建議:接在範圍的右邊,一行
    Item {
        anchors.left: scopes.right
        anchors.leftMargin: 16
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.verticalCenter: scopes.verticalCenter
        height: scopes.height
        visible: (page.advice.text || "") !== ""
        Icon {
            id: adviceIcon
            anchors.verticalCenter: parent.verticalCenter
            glyph: Constants.icoInfo
            size: 15
            color: Constants.primary
        }
        Txt {
            anchors.left: adviceIcon.right
            anchors.leftMargin: 8
            anchors.right: adviceButton.visible ? adviceButton.left : parent.right
            anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
            font.pixelSize: Constants.sizeSmall
            lineHeight: 1.25
            text: page.advice.text || ""
        }
        ActionButton {
            id: adviceButton
            glyph: Constants.icoNext
            visible: (page.advice.kind || "") !== "" && page.advice.kind !== page.scope.kind
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            text: page.advice.kind === "changed" ? qsTr("改成只檢查異動") : page.advice.kind === "full" ? qsTr("改成全專案") : qsTr("套用")
            onClicked: Backend.setScanScopeKind(page.advice.kind)
        }
    }

    // ================= 左邊:範圍圖 =================
    Rectangle {
        id: stage
        x: page.side
        anchors.top: scopes.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: parent.width - page.side * 2 - page.rail - 14
        radius: Constants.cardRadius
        color: Constants.space
        border.width: 1
        border.color: Constants.line
        clip: true

        // 工具列(窄的時候自動換行)
        Flow {
            id: tools
            x: 14; y: 12
            width: (changeList.visible ? changeList.x : stage.width) - 28
            spacing: 10
            Segmented {
                segmentWidth: 76
                options: [{ "key": "layers", "label": qsTr("檔案分層") }, { "key": "modules", "label": qsTr("模組") }, { "key": "3d", "label": "3D" }]
                value: page.view
                onChosen: function (key) { page.view = key }
            }
            Segmented {
                visible: page.view === "3d"
                segmentWidth: 58
                options: [{ "key": "module", "label": qsTr("模組") }, { "key": "file", "label": qsTr("檔案") }]
                value: page.solidKind
                onChosen: function (key) { page.solidKind = key }
                HoverHandler { id: solidHover }
                ToolTip.visible: solidHover.hovered
                ToolTip.delay: 400
                ToolTip.text: qsTr("3D 圖上的每一顆球是一個模組,還是一個檔案")
            }
            // 圖上的文字(名稱)要顯示哪些:只影響文字,不影響圓點與線
            Row {
                spacing: 6
                Txt {
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("名稱文字")
                    font.pixelSize: Constants.sizeSmall
                    muted: true
                }
                Segmented {
                    segmentWidth: 54
                    options: [{ "key": "scope", "label": qsTr("重點") }, { "key": "all", "label": qsTr("全部") }, { "key": "none", "label": qsTr("隱藏") }]
                    value: page.labelMode
                    onChosen: function (key) { page.labelMode = key }
                    HoverHandler { id: labelHover }
                    ToolTip.visible: labelHover.hovered
                    ToolTip.delay: 300
                    ToolTip.text: qsTr("圖上的名稱文字顯示哪些(圓點與線都不受影響):\n"
                                       + "重點:要檢查的、改過的、滑鼠指著的與它相連的才顯示名稱\n"
                                       + "全部:每一個都顯示名稱\n"
                                       + "隱藏:都不顯示,滑鼠指著時才顯示")
                }
            }
            // 找檔案:找專案裡全部的檔案(不只是圖上畫出來的)
            Field {
                id: search
                width: 220
                implicitHeight: 34
                font.pixelSize: Constants.sizeSmall
                placeholderText: Backend.keyText(qsTr("找檔案(Ctrl+F)"))       // macOS 寫成 ⌘F
                property int current: 0
                property var hits: text.trim() === "" ? [] : Backend.searchScopeFiles(text)
                onTextChanged: current = 0
                Keys.onDownPressed: current = Math.min(hits.length - 1, current + 1)
                Keys.onUpPressed: current = Math.max(0, current - 1)
                Keys.onEscapePressed: { text = ""; focus = false }
                onAccepted: if (hits.length > 0) { page.locateFile(hits[current].path); text = "" }
            }
            ActionButton {
                glyph: Constants.icoCopy
                text: qsTr("複製命令列")
                ToolTip.visible: hovered
                ToolTip.delay: 400
                ToolTip.text: qsTr("把目前的檢測方式與範圍換成一行命令(codereview scan …),貼到 CI、pre-commit 或終端機")
                onClicked: Backend.copyScanCommand(page.mode)
            }
            ActionButton {
                id: ciButton
                glyph: Constants.icoCode
                text: qsTr("複製 CI 設定")
                ToolTip.visible: hovered
                ToolTip.delay: 400
                ToolTip.text: qsTr("GitHub Actions 或 GitLab CI 的設定範本:每次推送都用快速檢測(不用 AI、不花錢),品質門檻沒過就擋下")
                onClicked: ciMenu.popup(ciButton, 0, ciButton.height + 4)
                ActionMenu {
                    id: ciMenu
                    objectName: "ciTemplateMenu"
                    items: [
                        { "text": qsTr("GitHub Actions"), "glyph": Constants.icoCopy, "action": function() { Backend.copyCiTemplate("github") } },
                        { "text": qsTr("GitLab CI"), "glyph": Constants.icoCopy, "action": function() { Backend.copyCiTemplate("gitlab") } }
                    ]
                }
            }
            ActionButton { glyph: Constants.icoPriority; visible: page.scope.kind === "modules"; text: qsTr("挑最需要的 5 個"); onClicked: Backend.selectTopModules(5) }
            ActionButton {
                glyph: Constants.icoBoxSelect
                visible: page.scope.kind === "modules" && page.view === "layers"
                primary: fileLayers.boxing
                text: fileLayers.boxing ? qsTr("框選中(再按一次結束)") : qsTr("框選")
                onClicked: fileLayers.boxing = !fileLayers.boxing
                ToolTip.visible: hovered
                ToolTip.delay: 400
                ToolTip.text: qsTr("在圖上拖出一個框,框到的檔案一次加入檢查。平常按住 Shift 拖曳也可以框選。")
            }
            ActionButton { visible: page.scope.kind === "modules"; glyph: Constants.icoTimeline; text: qsTr("模組清單"); onClicked: picker.open() }
            ActionButton {
                glyph: Constants.icoClearSelection
                visible: page.scope.kind === "modules" && ((page.scope.pickedFiles || 0) + (page.scope.pickedModules || 0)) > 0
                text: qsTr("清除選取")
                onClicked: Backend.clearScanSelection()
            }
        }

        // 快選:一次勾一群檔案(新加的、改過的、有問題的…)。勾起來就加入檢查,取消就拿掉
        Flow {
            id: quick
            x: 14
            anchors.top: tools.bottom
            anchors.topMargin: visible ? 8 : 0
            width: tools.width
            height: visible ? implicitHeight : 0
            visible: page.scope.kind === "modules" && page.scope.available
            spacing: 6
            Txt {
                height: 26
                verticalAlignment: Text.AlignVCenter
                text: qsTr("快選")
                font.pixelSize: Constants.sizeSmall
                font.weight: Font.Bold
            }
            Repeater {
                model: quick.visible ? Backend.quickPicks : []
                delegate: AbstractButton {
                    Accessible.role: Accessible.Button
                    Accessible.name: chip.modelData.label + " " + chip.modelData.count
                    id: chip
                    objectName: "quickPick_" + modelData.key
                    required property var modelData
                    height: 26
                    enabled: modelData.count > 0
                    leftPadding: 8; rightPadding: 10
                    hoverEnabled: true
                    onClicked: Backend.setQuickPick(modelData.key, !modelData.on)
                    background: Rectangle {
                        radius: 3
                        color: chip.modelData.on ? Constants.primarySoft : chip.hovered ? Constants.hover : "transparent"
                        border.width: chip.visualFocus ? 2 : 1
                        border.color: chip.visualFocus ? Constants.focus : chip.modelData.on ? Constants.primary : Constants.line
                        opacity: chip.enabled ? 1 : 0.4
                    }
                    contentItem: Row {
                        spacing: 6
                        Rectangle {                            // 方形的勾選框
                            anchors.verticalCenter: parent.verticalCenter
                            width: 12; height: 12; radius: 1
                            color: chip.modelData.on ? Constants.primary : "transparent"
                            border.width: chip.modelData.on ? 0 : 1.2
                            border.color: Constants.inkFaint
                        }
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            text: chip.modelData.label + " " + chip.modelData.count
                            font.pixelSize: Constants.sizeTiny
                        }
                    }
                }
            }
        }
        Item {
            id: viewArea
            anchors.top: quick.bottom
            anchors.topMargin: 8
            anchors.left: parent.left
            anchors.right: changeList.visible ? changeList.left : parent.right
            anchors.bottom: summary.top
            anchors.bottomMargin: 6
            FileLayers {
                id: fileLayers
                anchors.fill: parent
                visible: page.view === "layers" && page.scope.available && page.visible
                labels: page.labelMode
                pickable: page.scope.kind === "modules"
                onBoxPicked: function (paths) { Backend.addScanFiles(paths) }
                onPicked: function (path) {
                    page.focusFile = path
                    page.focusHit = Backend.searchScopeFiles(path).filter(function (h) { return h.path === path })[0] || null
                }
            }
            FileLayers {
                anchors.fill: parent
                kind: "module"
                visible: page.view === "modules" && page.scope.available && page.visible
                labels: page.labelMode
                pickable: page.scope.kind === "modules"
                source: visible ? page.moduleLayers(Backend.moduleMap) : null
            }
            ModuleMap {
                anchors.fill: parent
                anchors.margins: 6
                visible: page.view === "3d" && page.scope.available && page.visible
                mode: "3d"
                kind: page.solidKind
                source: visible && page.solidKind === "file" ? page.fileSolid(Backend.scopeLayers) : null
                labels: page.labelMode
                pickable: page.scope.kind === "modules"
            }
            // 搜尋的結果:打字時列在搜尋框下面,上下鍵選、Enter 定位
            Rectangle {
                visible: search.activeFocus && search.hits.length > 0
                x: Math.min(search.x, parent.width - width - 8)
                y: 0
                z: 60
                width: 380
                height: Math.min(hitList.contentHeight, 320) + 8
                radius: 6
                color: Constants.alpha(Constants.panelInk, 0.97)
                border.width: 1
                border.color: Constants.line
                ListView {
                    id: hitList
                    x: 4; y: 4
                    width: parent.width - 8
                    height: parent.height - 8
                    clip: true
                    model: search.hits
                    currentIndex: search.current
                    delegate: AbstractButton {
                        Accessible.role: Accessible.ListItem
                        Accessible.name: hit.modelData.name
                        id: hit
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        height: 40
                        hoverEnabled: true
                        onClicked: { page.locateFile(modelData.path); search.text = "" }
                        background: Rectangle {
                            radius: 4
                            color: hit.index === search.current ? Constants.primarySoft : hit.hovered ? Constants.hover : "transparent"
                        }
                        contentItem: Column {
                            leftPadding: 8
                            spacing: 1
                            Txt {
                                width: hit.width - 16
                                elide: Text.ElideMiddle
                                text: (hit.modelData.picked ? "✓ " : "") + hit.modelData.name
                                font.pixelSize: Constants.sizeSmall
                            }
                            Txt {
                                width: hit.width - 16
                                elide: Text.ElideMiddle
                                text: (hit.modelData.folder || qsTr("(根目錄)")) + qsTr(" · 用到 %1 個、被 %2 個用到").arg(hit.modelData.uses).arg(hit.modelData.usedBy)
                                font.pixelSize: Constants.sizeTiny
                                muted: true
                            }
                        }
                    }
                }
            }
            // 定位或點到的檔案:路徑、關係,以及加入檢測的按鈕
            Rectangle {
                id: fileCard
                visible: page.focusHit !== null && page.view === "layers"
                readonly property bool picked: page.focusHit !== null && (page.scope.picked || []).indexOf(page.focusHit.path) >= 0
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.margins: 10
                z: 55
                width: Math.min(parent.width - 20, 360)
                height: cardColumn.implicitHeight + 20
                radius: 6
                color: Constants.alpha(Constants.panelInk, 0.95)
                border.width: 1
                border.color: Constants.line
                Column {
                    id: cardColumn
                    x: 12; y: 10
                    width: parent.width - 24
                    spacing: 6
                    Txt {
                        width: parent.width - 20
                        elide: Text.ElideMiddle
                        font.weight: Font.Bold
                        text: page.focusHit ? page.focusHit.name : ""
                    }
                    Txt {
                        width: parent.width
                        wrapMode: Text.WrapAnywhere
                        font.pixelSize: Constants.sizeTiny
                        muted: true
                        text: page.focusHit ? page.focusHit.path + "\n" + Constants.plural(qsTr("用到 %1 個檔案,被 %2 個檔案用到").arg(page.focusHit.uses).arg(page.focusHit.usedBy)) : ""
                    }
                    Flow {
                        width: parent.width
                        spacing: 6
                        visible: page.scope.kind === "modules"
                        ActionButton {
                            glyph: fileCard.picked ? Constants.icoCancel : Constants.icoAdd
                            text: fileCard.picked ? qsTr("不要檢查") : qsTr("加入檢查")
                            primary: !fileCard.picked
                            onClicked: Backend.toggleScanFile(page.focusHit.path)
                        }
                        ActionButton { glyph: Constants.icoAdd; text: qsTr("連同用到它的"); onClicked: Backend.addScanFileNeighbours(page.focusHit.path, "users") }
                        ActionButton { glyph: Constants.icoAdd; text: qsTr("連同它用到的"); onClicked: Backend.addScanFileNeighbours(page.focusHit.path, "imports") }
                    }
                    Txt {
                        visible: page.scope.kind !== "modules"
                        width: parent.width
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeTiny
                        muted: true
                        text: qsTr("要自己挑檔案檢查,請切到上面的「指定範圍」。")
                    }
                }
                AbstractButton {
                    Accessible.role: Accessible.Button
                    Accessible.name: qsTr("關閉")
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 6
                    width: 22; height: 22
                    onClicked: { page.focusHit = null; page.focusFile = "" }
                    contentItem: Txt { text: "✕"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; muted: true }
                    background: Item {}
                }
            }
            Txt {
                anchors.centerIn: parent
                width: parent.width - 60
                visible: !page.scope.available
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                muted: true
                // 右上角的建議已經說了「第一次請檢查整個專案」:這裡只說這張圖什麼時候會有(R7-1:同一件事不說三次)
                text: qsTr("檔案與模組的關係圖,第一次檢測整個專案之後才畫得出來。")
            }
        }
        Txt {
            id: summary
            objectName: "launchScopeSummary"
            // 沒檢測過時不顯示:原因已經寫在圖的中間與右上角的建議(R7-1)
            visible: page.scope.available === true
            x: 14
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 10
            width: (changeList.visible ? changeList.x : parent.width) - 28
            elide: Text.ElideRight
            color: page.scope.ready || page.scope.kind === "full" ? Constants.inkMuted : Constants.high
            font.pixelSize: Constants.sizeSmall
            text: !page.scope.available ? page.scope.reason : page.scope.summary
        }

        // 只檢查異動:異動的檔案
        Rectangle {
            id: changeList
            visible: page.scope.kind === "changed"
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: visible ? Math.min(320, parent.width * 0.36) : 0
            color: Constants.card
            Rectangle { width: 1; height: parent.height; color: Constants.line }
            readonly property var all: visible ? Backend.scopeChanges : []
            readonly property var rows: page.changeFilter === "all" ? all : all.filter(function (r) { return r.state === page.changeFilter })
            function count(state) { return all.filter(function (r) { return r.state === state }).length }
            Txt {
                id: changeTitle
                x: 14; y: 14
                font.weight: Font.Bold
                font.pixelSize: Constants.sizeSmall
                text: page.scope.known === false ? qsTr("正在比對哪些檔案改過…") : qsTr("異動的檔案 %1").arg(changeList.all.length)
            }
            Flow {
                id: changeChips
                x: 12
                anchors.top: changeTitle.bottom
                anchors.topMargin: 10
                width: parent.width - 24
                spacing: 6
                Repeater {
                    model: [{ "key": "all", "t": qsTr("全部") }, { "key": "changed", "t": qsTr("改過") }, { "key": "added", "t": Constants.tx("新增") },
                            { "key": "deleted", "t": qsTr("已刪除") }, { "key": "related", "t": qsTr("相關") }]
                    delegate: AbstractButton {
                        Accessible.role: Accessible.RadioButton
                        Accessible.name: chip.modelData.t + " " + chip.n
                        id: chip
                        required property var modelData
                        readonly property int n: modelData.key === "all" ? changeList.all.length : changeList.count(modelData.key)
                        visible: n > 0 || modelData.key === "all"
                        height: 24
                        leftPadding: 9; rightPadding: 9
                        hoverEnabled: true
                        onClicked: page.changeFilter = modelData.key
                        background: Rectangle {
                            radius: 2
                            color: page.changeFilter === chip.modelData.key ? Constants.primarySoft : chip.hovered ? Constants.hover : "transparent"
                            border.width: 1
                            border.color: page.changeFilter === chip.modelData.key ? Constants.primary : Constants.line
                        }
                        contentItem: Txt { text: chip.modelData.t + " " + chip.n; font.pixelSize: Constants.sizeTiny; verticalAlignment: Text.AlignVCenter }
                    }
                }
            }
            ListView {
                anchors.top: changeChips.bottom
                anchors.topMargin: 8
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 8
                x: 8
                width: parent.width - 14
                clip: true
                model: changeList.rows
                ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    required property var modelData
                    width: ListView.view.width - 8
                    height: 24
                    readonly property color tone: modelData.state === "added" ? Constants.ok : modelData.state === "deleted" ? Constants.critical
                                                : modelData.state === "related" ? Constants.inkFaint : Constants.high
                    Rectangle { x: 4; anchors.verticalCenter: parent.verticalCenter; width: 3; height: 14; color: parent.tone }
                    Txt {
                        anchors.left: parent.left
                        anchors.leftMargin: 14
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        elide: Text.ElideMiddle
                        text: modelData.path
                        font.pixelSize: Constants.sizeSmall
                        color: modelData.state === "related" ? Constants.inkMuted : Constants.ink
                        font.strikeout: modelData.state === "deleted"
                    }
                }
            }
        }
    }

    // ================= 右邊:怎麼檢測、開始 =================
    Rectangle {
        id: rail
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: stage.top
        anchors.bottom: stage.bottom
        width: page.rail
        radius: Constants.cardRadius
        color: Constants.card

        Txt {
            id: railTitle
            x: 16; y: 14
            text: qsTr("檢測方式")
            font.weight: Font.Bold
        }
        AbstractButton {
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("設成這個專案的預設")
            id: defaultLink
            anchors.right: parent.right
            anchors.rightMargin: 16
            anchors.verticalCenter: railTitle.verticalCenter
            visible: page.mode !== Backend.projectDefaultMode
            hoverEnabled: true
            onClicked: Backend.setProjectDefaultMode(page.mode)
            contentItem: Txt {
                text: qsTr("設成這個專案的預設")
                color: defaultLink.hovered ? Constants.primaryStrong : Constants.primary
                font.pixelSize: Constants.sizeTiny
            }
            background: Item {}
        }
        // 中間這段(方式、會做什麼、選項)放不下時可以捲動,不會壓到下面的開始前檢查與開始按鈕(小螢幕、英文較長時)
        Flickable {
            id: railScroll
            anchors.top: railTitle.bottom
            anchors.topMargin: 10
            anchors.bottom: optionBox.visible ? optionBox.top : checkBox.top
            anchors.bottomMargin: optionBox.visible ? 0 : 10
            width: parent.width
            clip: true
            contentWidth: width
            contentHeight: whatItDoes.y + whatItDoes.height + 10
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: railScroll.contentHeight > railScroll.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
        // 五種方式:一列一種,時間與費用依這次的範圍換算
        Column {
            id: modeList
            x: 10
            y: 0
            width: parent.width - 20
            spacing: 2
            Repeater {
                model: page.modes
                delegate: AbstractButton {
                    id: modeRow
                    required property var modelData
                    readonly property bool active: page.mode === modelData.key
                    width: modeList.width
                    height: 36
                    hoverEnabled: true
                    onClicked: Backend.chooseLaunchMode(modelData.key)
                    ToolTip.visible: hovered
                    ToolTip.delay: 450
                    ToolTip.text: modelData.lead + "\n" + qsTr("會做:") + page.features.filter(function (f, i) { return modelData.has[i] }).join(Constants.listSep)
                    background: Rectangle {
                        radius: 3
                        color: modeRow.active ? Constants.primarySoft : modeRow.hovered ? Constants.hover : "transparent"
                        Rectangle { visible: modeRow.active; width: 3; height: parent.height; color: Constants.primary }
                    }
                    contentItem: Item {
                        Txt {
                            id: modeName
                            x: 14
                            anchors.verticalCenter: parent.verticalCenter
                            text: modeRow.modelData.name
                            font.weight: modeRow.active ? Font.Bold : Font.Normal
                            color: modeRow.active ? Constants.primaryStrong : Constants.ink
                        }
                        Txt {
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            muted: !modeRow.active
                            font.pixelSize: Constants.sizeSmall
                            text: (page.estimate(modeRow.modelData.key) || modeRow.modelData.time) + "  ·  " + page.cost(modeRow.modelData.key)
                        }
                    }
                }
            }
        }
        Rectangle { id: rule1; x: 16; anchors.top: modeList.bottom; anchors.topMargin: 12; width: parent.width - 32; height: 1; color: Constants.line }
        // 選到的方式會做什麼
        Column {
            id: whatItDoes
            x: 16
            anchors.top: rule1.bottom
            anchors.topMargin: 12
            width: parent.width - 32
            spacing: 6
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeSmall
                lineHeight: 1.3
                text: page.current.lead
            }
            // 會做的事:做的亮、不做的淡,排成一段一段的小標籤
            Flow {
                id: featureFlow
                width: parent.width
                spacing: 6
                Repeater {
                    model: page.features.length
                    delegate: Rectangle {
                        id: chip
                        required property int index
                        readonly property bool on: page.current.has[index]
                        HoverHandler { id: chipHover }
                        ToolTip.visible: chipHover.hovered
                        ToolTip.delay: 200
                        ToolTip.text: page.featureTips[index] + (on ? "" : "\n\n" + qsTr("這個方式不會做這一項。"))
                        // 比這一欄寬的(德文、法文的長標籤)收在欄寬裡,用 … 收起來;滑過去看完整的說明(R7-1)
                        width: Math.min(featureText.implicitWidth + 16, featureFlow.width)
                        height: 24
                        radius: 2
                        color: on ? Constants.alpha(Constants.ok, 0.10) : "transparent"
                        border.width: 1
                        border.color: chipHover.hovered ? Constants.ink : on ? Constants.alpha(Constants.ok, 0.45) : Constants.line
                        Txt {
                            id: featureText
                            anchors.centerIn: parent
                            width: Math.min(implicitWidth, chip.width - 16)
                            elide: Text.ElideRight
                            text: (parent.on ? "✓ " : "") + page.features[index] + "  ⓘ"
                            font.pixelSize: Constants.sizeTiny
                            color: parent.on ? Constants.ink : Constants.inkGhost
                            font.strikeout: !parent.on
                        }
                    }
                }
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeTiny
                lineHeight: 1.3
                text: page.plan.total > 0 ? Constants.plural(qsTr("全部 %1 項檢查裡,這個專案會執行 %2 項;%3 項不適用,%4 項不會執行。")
                                                .arg(page.plan.total).arg(page.plan.ran).arg(page.plan.na).arg(page.plan.notrun)) : ""
            }
        }
        }
        // 選項:放在捲動區外面、開始前的檢查上面,一直看得到(R7-1:英文的功能標籤比較長,
        // 原本放在捲動區最下面,1280×800 時整個被擠到分隔線下面看不到)
        Column {
            id: optionBox
            objectName: "launchOptions"
            x: 12
            anchors.bottom: checkBox.top
            anchors.bottomMargin: 10
            width: parent.width - 24
            spacing: 0
            // 沒有檢測過時這些選項沒有意義(沒有「已經沒問題」的檔案,也沒有異動):整塊收起來。
            // 每一種範圍至少有一個選項;不能用子項的 visible 判斷(父項看不見時子項的 visible 也是 false,會一直收著)
            visible: page.scope.available === true
            Rectangle { x: 4; width: parent.width - 8; height: 1; color: Constants.line }
            Item { width: 1; height: 6 }
            SharpCheck {
                id: skipBox
                objectName: "launchSkipClean"
                width: optionBox.width
                visible: page.scope.kind !== "changed"
                checked: page.scope.skipClean
                text: qsTr("略過已經沒問題、也沒有改過的檔案")
                ToolTip.visible: hovered && implicitWidth > width
                ToolTip.text: text
                onToggled: Backend.setSkipClean(checked)
            }
            SharpCheck {
                id: keepBox
                width: optionBox.width
                visible: page.scope.kind !== "changed" && page.scope.skipClean
                checked: page.scope.keepRelated
                text: qsTr("但有改過的模組的相關模組不略過")
                ToolTip.visible: hovered && implicitWidth > width
                ToolTip.text: text
                onToggled: Backend.setKeepRelated(checked)
            }
            SharpCheck {
                id: relatedBox
                width: optionBox.width
                visible: page.scope.kind !== "full" && page.scope.kind !== "branch"
                checked: page.scope.related
                text: page.scope.kind === "changed" ? qsTr("連同匯入了異動檔案的檔案一起檢查") : qsTr("連同和它有關的模組一起檢查")
                ToolTip.visible: hovered && implicitWidth > width
                ToolTip.text: text
                onToggled: Backend.setScanRelated(checked)
            }
        }
        // 開始前的檢查:要注意的直接寫出來,滑鼠指著看全部
        Column {
            id: checkBox
            x: 16
            anchors.bottom: startButton.top
            anchors.bottomMargin: 12
            width: parent.width - 32
            spacing: 4
            readonly property var warns: page.checks.filter(function (c) { return c.level !== "ok" })
            HoverHandler { id: checkHover }
            ToolTip.visible: checkHover.hovered
            ToolTip.delay: 250
            ToolTip.text: page.checks.map(function (c) { return (c.level === "ok" ? "✓ " : c.level === "warn" ? "! " : "✗ ") + c.text }).join("\n")
            Txt {
                width: parent.width
                elide: Text.ElideRight
                font.pixelSize: Constants.sizeSmall
                font.weight: Font.Bold
                color: checkBox.warns.length > 0 ? Constants.high : Constants.ok
                text: checkBox.warns.length > 0 ? Constants.plural(qsTr("開始前的檢查:%1 項要注意").arg(checkBox.warns.length))
                                                : Constants.plural(qsTr("開始前的檢查:%1 項都沒問題").arg(page.checks.length))
            }
            // 要注意的整句寫出來(最多三行;更長的滑鼠指著看全文),不再一行就被「…」切掉
            Repeater {
                model: checkBox.warns.slice(0, 2)
                delegate: Txt {
                    required property var modelData
                    width: checkBox.width
                    wrapMode: Text.WordWrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.25
                    color: modelData.level === "error" ? Constants.critical : Constants.inkMuted
                    text: modelData.text
                }
            }
        }
        // 開始:整排寬,不能按的時候直接寫原因
        ActionButton {
            id: startButton
            x: 16
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 16
            width: parent.width - 32
            height: 44
            primary: true
            glyph: Backend.previewBusy || page.scope.known === false ? "" : Constants.icoPlay
            enabled: Backend.state !== "scanning" && Backend.previewFiles > 0 && !Backend.previewBusy && page.scope.ready
            text: Backend.state === "scanning" ? qsTr("正在檢測中")
                : Backend.previewBusy ? qsTr("正在計算專案大小…")
                : Backend.previewFiles <= 0 ? qsTr("這個資料夾沒有可以檢測的程式檔")
                : page.scope.kind === "modules" && !page.scope.ready ? qsTr("請先在範圍圖上挑模組")
                : page.scope.kind === "changed" && !page.scope.ready ? (page.scope.known === false ? qsTr("正在比對哪些檔案改過…") : qsTr("沒有異動,不用檢查"))
                : page.scope.kind === "branch" && !page.scope.ready ? qsTr("這個分支沒有可以檢查的改動")
                : qsTr("開始%1檢測").arg(page.current.name) + (page.scope.kind !== "full" ? Constants.plural(qsTr(" · %1 個檔案").arg(page.scope.files)) : "")
            onClicked: Backend.startScan(page.mode)
        }
    }

    ModulePicker {
        id: picker
        objectName: "launchModulePicker"
    }
}
