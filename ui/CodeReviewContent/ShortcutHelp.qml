import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 說明(F1、Ctrl+/ 或頁首的「說明」打開,Esc 關閉):目前這一頁是什麼,以及快捷鍵。
Popup {
    id: help

    // 每一頁是什麼、什麼時候用(打開說明時最上面先講目前這一頁)
    readonly property var pages: ({
        "projects": { "title": qsTr("所有專案"), "what": qsTr("加進來的每個專案、最近一次的評級與問題數。點一列打開那個專案;右上角可以新增專案。") },
        "control": { "title": qsTr("專案管制表"), "what": qsTr("所有專案的進度一張表:問題、修改流程走到哪、AI 花了多少。可以匯出成 CSV 給主管或稽核。") },
        "tutorial": { "title": qsTr("教學"), "what": qsTr("一步一步教怎麼用 Argus:從加入專案、檢測、看問題到修好。左右鍵換步驟,「去試試看」直接到那一頁。") },
        "knowledge": { "title": qsTr("知識庫"), "what": qsTr("每一條檢查規則與 AI 檢測方法在找什麼、怎麼判斷。也可以新增自己的檢測方法,採用之後 AI 審查才會用。") },
        "launch": { "title": qsTr("檢測台"), "what": qsTr("選要檢查的範圍(整個專案或幾個模組)和檢測方式,再開始檢測。檢測中會看到每一步在做什麼。") },
        "overview": { "title": qsTr("總覽"), "what": qsTr("這個專案現在的健康評級、待處理的問題、全部修完大約要多久、和上一次比改了什麼,以及建議先處理哪些。") },
        "features": { "title": qsTr("功能地圖"), "what": qsTr("從介面出發:某個按鈕呼叫了哪些程式、讀寫哪些資料表、資料從哪裡來。改功能之前用它看會影響到哪裡。") },
        "findings": { "title": qsTr("問題"), "what": qsTr("這次檢測找到的每個問題,可以篩選、標記誤報或接受風險、匯出修改包給 AI 代理,並追蹤修好了沒有。") },
        "checks": { "title": qsTr("檢查項目"), "what": qsTr("這次跑了哪些檢查、每一項找到幾個問題、哪些工具沒有執行。想知道某類問題有沒有被檢查,看這裡。") },
        "architecture": { "title": qsTr("架構圖"), "what": qsTr("模組之間誰依賴誰、哪裡有循環依賴;另有風險矩陣、樹狀地圖、依賴矩陣、呼叫鏈與立體圖。") },
        "dataflow": { "title": qsTr("資料流"), "what": qsTr("外部輸入(網址參數、表單、檔案)經過哪些函式、最後流到哪裡,有沒有在中途被檢查或轉換。") },
        "database": { "title": qsTr("資料庫"), "what": qsTr("從程式推出來的資料表、欄位與關聯,以及哪些函式讀寫哪張表。") },
        "trial": { "title": qsTr("測試"), "what": qsTr("在專案的副本裡用模擬資料實際執行一個函式,看它回傳什麼、會不會出錯。不會改到你的專案。") },
        "trust": { "title": qsTr("可信度"), "what": qsTr("這套工具這次做了哪些檢查、準不準、程式碼送去了哪裡、哪些規則常誤報。判斷檢測結果能不能信,看這裡。") },
        "ask": { "title": qsTr("問答"), "what": qsTr("用 AI 問關於這個專案的問題,回答會附上檔案與行號。每個回答可以評「有用」或「答錯了」。") },
        "history": { "title": qsTr("歷史"), "what": qsTr("每一次檢測的分數與問題數變化、每一次執行的細節、修改的紀錄。點一列可以回看那一次的結果。") },
        "usage": { "title": qsTr("費用"), "what": qsTr("每一次檢測與修改用了多少 AI、花了多少錢,以及下一次檢測的預估。") },
        "project-settings": { "title": qsTr("專案設定"), "what": qsTr("這個專案的預設檢測方式、要排除的資料夾、品質門檻、停用的規則、測試指令。") },
        "settings": { "title": qsTr("設定"), "what": qsTr("整個程式的設定:AI 服務與金鑰、資料存放位置、評分方式、系統狀態、異常紀錄、版本資訊。") }
    })
    readonly property var current: pages[Backend.page] || null

    readonly property var groups: [
        { "title": qsTr("換頁"), "rows": [
            { "keys": "Ctrl+1 … Ctrl+9", "what": qsTr("跳到專案的第 1 到第 9 個頁籤(檢測台、總覽、功能地圖、問題…)") },
            { "keys": "Ctrl+Tab", "what": qsTr("下一個頁籤") },
            { "keys": "Ctrl+Shift+Tab", "what": qsTr("上一個頁籤") },
            { "keys": "Ctrl+Shift+A", "what": qsTr("所有專案") },
            { "keys": "Ctrl+,", "what": qsTr("設定") } ] },
        { "title": qsTr("動作"), "rows": [
            { "keys": "Ctrl+K", "what": qsTr("命令面板:找頁面、動作、專案、問題與檔案") },
            { "keys": "Ctrl+O", "what": qsTr("新增專案(選資料夾)") },
            { "keys": "Ctrl+Z", "what": qsTr("復原:在檢測台復原範圍選取,其他頁復原上一次的標記(誤報、接受風險、不值得修改)") },
            { "keys": "Ctrl+B", "what": qsTr("收起或展開側欄") },
            { "keys": "Ctrl+F", "what": qsTr("在檢測台找檔案") },
            { "keys": "Esc", "what": qsTr("關閉對話框") },
            { "keys": "F1  /  Ctrl+/", "what": qsTr("這份說明:這一頁是什麼,以及快捷鍵") } ] }
    ]

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(560, parent ? parent.width - 80 : 560)
    modal: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    padding: 28

    background: Rectangle {
        radius: Constants.cardRadius
        color: Constants.card
        border.width: 1
        border.color: Constants.line
    }
    contentItem: Column {
        spacing: 18
        // 這一頁是什麼
        Column {
            visible: help.current !== null
            width: parent.width
            spacing: 8
            Row {
                spacing: 10
                Icon { glyph: Constants.icoInfo; size: 18; color: Constants.primary; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: help.current ? qsTr("這一頁:%1").arg(help.current.title) : ""; font.pixelSize: Constants.sizeTitle; font.weight: Font.Bold }
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                lineHeight: 1.45
                text: help.current ? help.current.what : ""
            }
            Rectangle { width: parent.width; height: 1; color: Constants.line }
        }
        Row {
            spacing: 10
            Icon { glyph: Constants.icoKeyboard; size: 18; color: Constants.primary; anchors.verticalCenter: parent.verticalCenter }
            Txt { text: qsTr("快捷鍵"); font.pixelSize: Constants.sizeTitle; font.weight: Font.Bold }
        }
        Repeater {
            model: help.groups
            delegate: Column {
                required property var modelData
                width: parent.width
                spacing: 8
                Txt { text: modelData.title; muted: true; font.pixelSize: Constants.sizeSmall; font.weight: Font.Bold }
                Repeater {
                    model: modelData.rows
                    delegate: Row {
                        required property var modelData
                        spacing: 16
                        Rectangle {
                            width: 150; height: 26; radius: 4
                            color: Constants.raised
                            border.width: 1
                            border.color: Constants.line
                            Txt {
                                anchors.centerIn: parent
                                text: Backend.keyText(modelData.keys)     // macOS:Ctrl+K 寫成 ⌘K(Qt 在 Mac 把 Ctrl 對應到 Command)
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeSmall
                            }
                        }
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            width: help.availableWidth - 166
                            wrapMode: Text.WordWrap
                            text: modelData.what
                        }
                    }
                }
            }
        }
        ActionButton {
            glyph: Constants.icoCheck
            text: qsTr("知道了")
            onClicked: help.close()
        }
    }
}
