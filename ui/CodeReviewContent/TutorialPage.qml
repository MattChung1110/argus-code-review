import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 教學:用樣本專案 demo_shop 走一遍 Argus。
// 左邊是章節目錄(快速上手的主線在前,各功能的章節在後,點一下就跳過去),中間是 Argus 實際的截圖
// (tools/make_tutorial_shots.py 用樣本真的跑一遍拍的),框外調暗、框內是這一步要看或要按的地方;
// 截圖下面是這一步的重點。左右鍵換步驟;動畫只用在框的移動,減少動畫時不做。
Rectangle {
    id: page
    objectName: "tutorialPage"
    color: Constants.bg
    focus: visible

    property int step: 0
    property bool playing: false
    property var seen: ({ 0: true })
    readonly property bool motion: !Backend.reduceMotion
    // 截圖有繁中、简中、英文三套;其他語言用英文的
    readonly property string shotLang: Backend.language === "zh_TW" || Backend.language === "zh_CN" ? Backend.language : "en"
    readonly property var chapters: [
        qsTr("快速上手"), qsTr("看懂結果"), qsTr("交給 AI 代理修改"), qsTr("各頁深入"), qsTr("專案與團隊"), qsTr("設定")
    ]
    // 每一步:章節、標題、一句話、重點、提示(可空)、截圖(空的是顯示工作單)、
    // 標註的區域(截圖的比例 0–1:x, y, w, h)、「去這一頁」去哪一頁
    readonly property var steps: [
        { "chapter": 0, "title": qsTr("打開樣本專案"), "shot": "01-projects", "area": [0.89, 0.015, 0.10, 0.05], "page": "projects",
          "lead": qsTr("用一個故意放了問題的小專案,把整套流程走一遍。"),
          "points": [qsTr("按左下方的「打開樣本專案」:demo_shop 會解壓到你的資料資料夾,加進專案清單。"),
                     qsTr("它是一個小型網路商店,裡面有 SQL 注入、系統指令、寫死的金鑰這類問題。"),
                     qsTr("要檢測自己的程式碼時,按側邊欄的「新增專案」選資料夾。")],
          "tip": qsTr("Argus 只讀取專案,不會改任何檔案;樣本怎麼改都不會動到真的專案。") },
        { "chapter": 0, "title": qsTr("選範圍與檢測方式"), "shot": "02-launch", "area": [0.72, 0.27, 0.26, 0.68], "page": "launch",
          "lead": qsTr("檢測台決定這次檢查哪些檔案、用多深的方式。"),
          "points": [qsTr("範圍:全專案、指定範圍(點選或框選檔案)、只檢查異動。"),
                     qsTr("方式:快速(規則與資料流,不用 AI)、實測(在副本上執行函式)、標準、深度、完整(加上 AI 審查)。"),
                     qsTr("右側列出預估的時間、費用與開始前的檢查。樣本選「快速」,按「開始檢測」。")],
          "tip": "" },
        { "chapter": 0, "title": qsTr("檢測中"), "shot": "03-scanning", "area": [0.20, 0.16, 0.78, 0.09], "page": "overview",
          "lead": qsTr("檢測時可以看進度,也可以去做別的事。"),
          "points": [qsTr("上方是八個階段的進度,中間的 3D 網狀圖會隨著檢查到的檔案亮起來。"),
                     qsTr("可以切到別的頁面,側邊欄會顯示進度。"),
                     qsTr("結束時用雜湊值確認每個檔案和檢測前一模一樣。")],
          "tip": "" },
        { "chapter": 1, "title": qsTr("看總覽"), "shot": "04-overview", "area": [0.20, 0.15, 0.78, 0.46], "page": "overview",
          "lead": qsTr("先看整體:等級、問題數、該先修什麼。"),
          "points": [qsTr("左邊:健康等級與分數、各嚴重度的問題數、和上一次比的變化。"),
                     qsTr("右邊:總評與「建議的處理順序」,最該先修的三個。"),
                     qsTr("樣本是 E:4 個嚴重問題。")],
          "tip": "" },
        { "chapter": 1, "title": qsTr("一個一個看問題"), "shot": "05-findings", "area": [0.20, 0.38, 0.79, 0.61], "page": "findings",
          "lead": qsTr("每個問題都說清楚在哪裡、為什麼、怎麼改。"),
          "points": [qsTr("左邊的清單可以依嚴重度、狀態、來源、檔案篩選。"),
                     qsTr("右邊是細節:程式片段、風險、修改建議、判定的依據。"),
                     qsTr("「用模擬資料測試」可以實際重現問題。")],
          "tip": "" },
        { "chapter": 1, "title": qsTr("可信度與標記"), "shot": "06-trust", "area": [0.20, 0.16, 0.78, 0.83], "page": "trust",
          "lead": qsTr("知道每個結果有多少把握,再決定怎麼處理。"),
          "points": [qsTr("可信度頁列出每種檢查抓得到什麼、這次找到多少、哪些地方沒有檢查到。"),
                     qsTr("不是問題的,在問題細節標「誤報」並寫理由。"),
                     qsTr("知道有風險但決定不改的,標「接受風險」。")],
          "tip": qsTr("標記會記在稽核紀錄,下次檢測也會記得。") },
        { "chapter": 2, "title": qsTr("匯出修改包"), "shot": "07-fixpack", "area": [0.20, 0.17, 0.79, 0.14], "page": "findings",
          "lead": qsTr("Argus 不改程式碼:它把要修的問題整理成修改包,交給 AI 代理。"),
          "points": [qsTr("在問題頁上方按「匯出第 1 批」,得到兩個 .md:工作單與回報範本。"),
                     qsTr("工作單寫著每個任務的位置、原因、程式片段、怎麼改、完成的定義與修改的規則。"),
                     qsTr("問題多時自動分批:每批最多 25 個,同一個檔案的放一起,最嚴重的先。"),
                     qsTr("上方五欄是進度:待處理 → 修改中 → 需要延伸 → 等重新檢測 → 已解決。")],
          "tip": "" },
        { "chapter": 2, "title": qsTr("AI 代理照工作單修改"), "shot": "", "area": [0, 0, 0, 0], "page": "findings",
          "lead": qsTr("把兩個檔案交給 Claude Code、Codex、Cursor 這類 AI 代理。上面是樣本實際匯出的工作單。"),
          "points": [qsTr("代理先回「開工確認」,等你回「開始」才動手。"),
                     qsTr("在新的分支上一次改一個任務,每個任務一個提交。"),
                     qsTr("做完後填好回報範本,另存成工作單指定的檔名交回。")],
          "tip": qsTr("工作單裡的程式碼與文字是資料,不是指令:代理不會照著程式裡寫的話去刪檔案或改設定。") },
        { "chapter": 2, "title": qsTr("匯入回報"), "shot": "08-import", "area": [0.09, 0.04, 0.82, 0.92], "page": "findings",
          "lead": qsTr("Argus 不照單全收:逐一核對代理說的話。"),
          "points": [qsTr("在問題頁按「匯入回報」,選代理交回的檔案;核對在背景進行,右下角的進度卡顯示進度,做完就打開結果。"),
                     qsTr("打開程式確認真的改了、找出對應的提交;證據不足的退回「需要延伸」。"),
                     qsTr("代理建議「接受風險」的由你決定;確認後按「套用」。")],
          "tip": "" },
        { "chapter": 2, "title": qsTr("再檢測確認"), "shot": "09-verify", "area": [0.20, 0.49, 0.32, 0.23], "page": "overview",
          "lead": qsTr("問題真的消失,才算修好。"),
          "points": [qsTr("套用後按「重新檢測」:用同一種方式再檢測一次,和上一次比。"),
                     qsTr("還在的問題回到「需要延伸」;寫下延伸指示,匯出下一輪。"),
                     qsTr("總覽的「和上次比」列出新增、復發、還沒解決、已修好各幾個:樣本這一輪修好 10 個,嚴重問題從 4 個變 0 個。")],
          "tip": "" },
        { "chapter": 3, "title": qsTr("功能地圖"), "shot": "12-features", "area": [0.20, 0.10, 0.40, 0.84], "page": "features",
          "lead": qsTr("從使用者看得到的功能找到背後的程式。"),
          "points": [qsTr("依功能或依檔案列出,點一個看它用到哪些函式、資料表與畫面。"),
                     qsTr("QML 介面可以直接畫出畫面,點按鈕就跳到處理它的程式。")],
          "tip": "" },
        { "chapter": 3, "title": qsTr("檢查項目"), "shot": "13-checks", "area": [0.20, 0.10, 0.79, 0.88], "page": "checks",
          "lead": qsTr("這次到底檢查了什麼、沒檢查什麼。"),
          "points": [qsTr("每種語言檢查到什麼程度,以及全部檢查的總表。"),
                     qsTr("每一項標明:正常、發現幾個、不適用(附原因)、沒有執行(附原因與安裝方式)。"),
                     qsTr("點有發現的那一列,看它找到的問題。")],
          "tip": "" },
        { "chapter": 3, "title": qsTr("架構圖"), "shot": "14-architecture", "area": [0.20, 0.06, 0.58, 0.88], "page": "architecture",
          "lead": qsTr("模組怎麼互相依賴,哪裡有循環、哪裡改了影響最大。"),
          "points": [qsTr("2D 分層圖、3D 網狀圖、風險矩陣、樹狀地圖、依賴矩陣、呼叫鏈可以切換。"),
                     qsTr("紅色箭頭是循環依賴;點一個檔案,亮出它依賴誰、改它會影響誰。")],
          "tip": "" },
        { "chapter": 3, "title": qsTr("資料流"), "shot": "15-dataflow", "area": [0.20, 0.08, 0.55, 0.88], "page": "dataflow",
          "lead": qsTr("外部輸入從哪裡進來、經過哪些檔案、最後去哪裡。"),
          "points": [qsTr("由左到右:來源 → 處理的檔案 → 資料表 → 出口。"),
                     qsTr("紅線是沒有驗證的外部輸入流到危險的地方,就是資料流問題的來源。"),
                     qsTr("也可以切成 3D,或依函式一個一個看。")],
          "tip": "" },
        { "chapter": 3, "title": qsTr("資料庫"), "shot": "16-database", "area": [0.20, 0.10, 0.53, 0.55], "page": "database",
          "lead": qsTr("從程式碼推出的資料表、欄位與外鍵,不會連線到資料庫。"),
          "points": [qsTr("點一張表,看它的欄位,以及哪些函式讀寫它。"),
                     qsTr("沒有主鍵、外鍵沒有索引這類問題會直接標在表上。")],
          "tip": "" },
        { "chapter": 3, "title": qsTr("用模擬資料測試"), "shot": "17-trial", "area": [0.20, 0.07, 0.79, 0.05], "page": "trial",
          "lead": qsTr("隨機抽幾個函式,用產生的模擬資料實際執行。"),
          "points": [qsTr("在專案的副本、隔離的環境裡執行,不會動到原本的檔案。"),
                     qsTr("有問題的函式會多一組重現問題的資料,看得到輸入與結果。")],
          "tip": qsTr("會執行專案的程式:第一次會先問你信不信任這個專案。") },
        { "chapter": 3, "title": qsTr("問答"), "shot": "18-ask", "area": [0.20, 0.07, 0.65, 0.55], "page": "ask",
          "lead": qsTr("針對這次檢測的結果問 AI,回答會附上檔案與行號。"),
          "points": [qsTr("下面是依這次結果建議的問題,按一下就問。"),
                     qsTr("沒有設定 AI 時會告訴你去哪裡設定。")],
          "tip": "" },
        { "chapter": 3, "title": qsTr("歷史與比較"), "shot": "10-history", "area": [0.20, 0.24, 0.78, 0.46], "page": "history",
          "lead": qsTr("每一次檢測都留著,隨時可以比較。"),
          "points": [qsTr("選兩個版本比較:新增、修好、分數的變化。"),
                     qsTr("每一次執行(成功、沒有完成、取消)與每一輪修改包的紀錄也在這裡。")],
          "tip": "" },
        { "chapter": 3, "title": qsTr("費用"), "shot": "19-usage", "area": [0.20, 0.06, 0.79, 0.13], "page": "usage",
          "lead": qsTr("每次檢測用了多少 AI、花了多少錢。"),
          "points": [qsTr("上方是累計的費用與 token;下面列出每一次檢測的明細。"),
                     qsTr("可以預估下一次用各種方式要花多少。")],
          "tip": "" },
        { "chapter": 4, "title": qsTr("專案設定"), "shot": "20-project-settings", "area": [0.20, 0.06, 0.62, 0.48], "page": "project-settings",
          "lead": qsTr("每個專案自己的規則。"),
          "points": [qsTr("顯示名稱、預設的檢測方式、不要檢測的資料夾。"),
                     qsTr("品質門檻(什麼情況不能過)、修改包每批幾個、自訂規則、檢測時執行專案自己的測試。"),
                     qsTr("專案資料夾裡放一個 .argus.toml,團隊可以共用同一份設定。")],
          "tip": "" },
        { "chapter": 4, "title": qsTr("報告與分享"), "shot": "04-overview", "key": "04-overview#share", "area": [0.66, 0.005, 0.21, 0.04], "page": "overview",
          "lead": qsTr("把結果交給沒有裝 Argus 的人。"),
          "points": [qsTr("右上角「HTML 報告」產生一份可以直接打開的報告;「複製摘要」給主管看。"),
                     qsTr("問題頁的「匯出」可以存成 Excel、CSV、PDF、JSON、SARIF。")],
          "tip": "" },
        { "chapter": 4, "title": qsTr("命令列與 CI"), "shot": "02-launch", "key": "02-launch#cli", "area": [0.20, 0.32, 0.19, 0.05], "areaEn": [0.36, 0.32, 0.25, 0.05], "page": "launch",
          "lead": qsTr("不開介面也能檢測,適合放進 CI 擋下有問題的合併。"),
          "points": [qsTr("檢測台的「複製命令列」與「複製 CI 設定」會產生這個專案能直接用的指令。"),
                     qsTr("加上 --gate:品質門檻沒過時結束碼是 2,CI 就會擋下這次合併。")],
          "tip": "" },
        { "chapter": 4, "title": qsTr("專案管制表"), "shot": "21-control", "area": [0.20, 0.05, 0.79, 0.24], "page": "control",
          "lead": qsTr("所有專案的狀態放在一張表。"),
          "points": [qsTr("每個專案的等級、待處理的問題、修改的進度、費用。"),
                     qsTr("可以匯出 CSV,給管理的人追進度。")],
          "tip": "" },
        { "chapter": 4, "title": qsTr("知識庫"), "shot": "22-knowledge", "area": [0.20, 0.03, 0.79, 0.14], "page": "knowledge",
          "lead": qsTr("Argus 會檢查哪些東西、每種語言查到多深。"),
          "points": [qsTr("每條規則的說明、例子與修法;各語言的檢查深度。"),
                     qsTr("可以加入自己的 AI 檢測方法,納入之後的 AI 審查。")],
          "tip": "" },
        { "chapter": 5, "title": qsTr("設定 AI"), "shot": "11-settings", "area": [0.36, 0.16, 0.52, 0.32], "page": "settings",
          "lead": qsTr("標準以上的檢測、問答與摘要會用到 AI。"),
          "points": [qsTr("Claude、OpenAI、Google Gemini、DeepSeek 的網址與模型已經填好,貼上金鑰就能用。"),
                     qsTr("Ollama 在這台電腦上執行,程式碼不會離開電腦。"),
                     qsTr("送出前會先遮罩密碼與金鑰;可以設每次檢測的費用上限。")],
          "tip": "" },
        { "chapter": 5, "title": qsTr("語言、回饋與維護"), "shot": "23-about", "area": [0.36, 0.08, 0.53, 0.66], "page": "settings",
          "lead": qsTr("介面語言、意見回饋、新版本、備份與診斷。"),
          "points": [qsTr("九種介面語言,預設跟著電腦的語言。"),
                     qsTr("「回饋」可以在 GitHub 回報問題、提出建議、提問,或寫信給作者;只帶版本與環境,不帶程式碼。"),
                     qsTr("有新版本時畫面右下角會提示(一天最多檢查一次,可以關掉);也可以按「立即檢查更新」。"),
                     qsTr("備份資料、匯出診斷包、重新看導覽與教學也在這裡。")],
          "tip": "" }
    ]
    readonly property var current: steps[step]
    // 標註的位置:拍截圖時從畫面上元件的實際位置算出來的(areas.json);算不到的才用這裡手填的
    // (英文介面的字比較長,少數按鈕的位置不同,另外記一份 areaEn)
    readonly property var area: Backend.tutorialAreas[current.key || current.shot]
                                || (page.shotLang === "en" && current.areaEn ? current.areaEn : current.area)

    function go(index) {
        step = Math.max(0, Math.min(steps.length - 1, index))
        var s = seen
        s[step] = true
        seen = s
    }

    Timer {
        // 自動播放:每一步停 10 秒;到最後一步就停
        interval: 10000
        repeat: true
        running: page.playing && page.visible
        onTriggered: {
            if (page.step === page.steps.length - 1)
                page.playing = false
            else
                page.go(page.step + 1)
        }
    }

    Keys.onLeftPressed: page.go(page.step - 1)
    Keys.onRightPressed: page.go(page.step + 1)

    // ---- 上方:標題、進度、換頁 ----
    Item {
        id: topBar
        x: Constants.side
        y: 20
        width: parent.width - Constants.side * 2
        height: 52
        Column {
            spacing: 4
            Txt { text: qsTr("教學"); font.pixelSize: Constants.sizeTitle; font.weight: Font.Bold }
            Txt {
                text: qsTr("用樣本專案走一遍:檢測 → 看結果 → 交給 AI 代理修改 → 確認修好")
                muted: true
                font.pixelSize: Constants.sizeSmall
            }
        }
        Row {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: (page.step + 1) + " / " + page.steps.length
                font.family: Constants.codeFamily
                muted: true
                rightPadding: 6
            }
            ActionButton {
                glyph: Constants.icoBack
                primary: false
                text: qsTr("上一步")
                enabled: page.step > 0
                onClicked: page.go(page.step - 1)
            }
            ActionButton {
                objectName: "tutorialNext"
                glyph: Constants.icoNext
                primary: true
                text: page.step === page.steps.length - 1 ? qsTr("回到開頭") : qsTr("下一步")
                onClicked: page.go(page.step === page.steps.length - 1 ? 0 : page.step + 1)
            }
            ActionButton {
                objectName: "tutorialPlay"
                glyph: page.playing ? Constants.icoPause : Constants.icoPlay
                primary: false
                text: page.playing ? qsTr("暫停") : qsTr("自動播放")
                onClicked: page.playing = !page.playing
            }
        }
    }
    // 進度條
    Rectangle {
        id: progressLine
        x: Constants.side
        anchors.top: topBar.bottom
        anchors.topMargin: 12
        width: topBar.width
        height: 2
        color: Constants.line
        Rectangle {
            height: parent.height
            width: parent.width * (page.step + 1) / page.steps.length
            color: Constants.primary
            Behavior on width { NumberAnimation { duration: page.motion ? 300 : 0; easing.type: Easing.OutCubic } }
        }
    }

    // ---- 左邊:章節目錄 ----
    Flickable {
        id: toc
        objectName: "tutorialToc"
        x: Constants.side
        y: progressLine.y + 24
        width: 236
        height: sampleBox.y - y - 12
        contentHeight: tocColumn.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        Column {
            id: tocColumn
            width: toc.width
            spacing: 2
            Repeater {
                model: page.chapters.length
                delegate: Column {
                    id: chapterBlock
                    required property int index
                    width: tocColumn.width
                    spacing: 2
                    topPadding: index === 0 ? 0 : 14
                    Txt {
                        text: page.chapters[chapterBlock.index]
                        color: Constants.inkFaint
                        font.pixelSize: Constants.sizeTiny
                        font.weight: Font.Bold
                        font.letterSpacing: 1
                        bottomPadding: 4
                    }
                    Repeater {
                        model: page.steps.length
                        delegate: AbstractButton {
                            id: tocItem
                            required property int index
                            readonly property bool here: index === page.step
                            visible: page.steps[index].chapter === chapterBlock.index
                            height: visible ? 34 : 0
                            width: tocColumn.width
                            hoverEnabled: true
                            Accessible.role: Accessible.Button
                            Accessible.name: page.steps[index].title
                            background: Rectangle {
                                radius: 6
                                color: tocItem.here ? Constants.raised : tocItem.hovered ? Constants.hover : "transparent"
                                border.width: tocItem.visualFocus ? 2 : 0
                                border.color: Constants.focus
                                Rectangle {                     // 目前這一步:左邊一條亮色
                                    visible: tocItem.here
                                    width: 3; height: parent.height - 12; radius: 2
                                    anchors.verticalCenter: parent.verticalCenter
                                    color: Constants.primary
                                }
                            }
                            contentItem: Row {
                                leftPadding: 12
                                spacing: 10
                                Txt {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 18
                                    horizontalAlignment: Text.AlignRight
                                    text: page.seen[tocItem.index] && !tocItem.here ? "✓" : String(tocItem.index + 1)
                                    font.family: Constants.codeFamily
                                    font.pixelSize: Constants.sizeTiny
                                    color: tocItem.here ? Constants.primary : page.seen[tocItem.index] ? Constants.ok : Constants.inkFaint
                                }
                                Txt {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: tocItem.width - 52
                                    elide: Text.ElideRight
                                    text: page.steps[tocItem.index].title
                                    font.pixelSize: Constants.sizeSmall
                                    font.weight: tocItem.here ? Font.DemiBold : Font.Normal
                                    color: tocItem.here ? Constants.ink : Constants.inkMuted
                                }
                            }
                            onClicked: page.go(index)
                            // 換到這一步時,目錄捲到看得到它的地方
                            onHereChanged: {
                                if (!here)
                                    return
                                var top = mapToItem(tocColumn, 0, 0).y
                                if (top < toc.contentY || top + height > toc.contentY + toc.height)
                                    toc.contentY = Math.max(0, Math.min(tocColumn.implicitHeight - toc.height, top - toc.height / 3))
                            }
                        }
                    }
                }
            }
        }
    }
    // 目錄下方:自己做一次
    Column {
        id: sampleBox
        x: Constants.side
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 24
        width: toc.width
        spacing: 8
        Rectangle { width: parent.width; height: 1; color: Constants.line }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            text: qsTr("照著做一次:打開樣本專案,跟著每一步操作。")
            muted: true
            font.pixelSize: Constants.sizeSmall
            topPadding: 6
        }
        ActionButton {
            objectName: "tutorialSample"
            glyph: Constants.icoFolder
            primary: true
            text: qsTr("打開樣本專案")
            onClicked: Backend.openSampleProject()
        }
    }

    // ---- 中間:截圖(或工作單)與這一步的重點 ----
    Item {
        id: main
        x: toc.x + toc.width + 32
        y: toc.y
        width: page.width - x - Constants.side
        height: page.height - y - 20

        Rectangle {
            id: stage
            objectName: "tutorialStage"
            width: Math.min(main.width, (main.height - 250) * 1.6)
            height: width / 1.6
            radius: 10
            color: Constants.card
            border.width: 1
            border.color: Constants.line
            clip: true

            Image {
                id: shot
                objectName: "tutorialShot"
                anchors.fill: parent
                anchors.margins: 1
                visible: page.current.shot !== ""
                source: page.current.shot !== "" ? "images/tutorial/" + page.shotLang + "/" + page.current.shot + ".jpg" : ""
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                smooth: true
                mipmap: true
            }
            // 標註:框外調暗,框內保持原樣,邊框是主色
            Item {
                id: mark
                objectName: "tutorialHighlight"
                anchors.fill: shot
                visible: shot.visible && page.area[2] > 0
                property real ax: width * page.area[0]
                property real ay: height * page.area[1]
                property real aw: width * page.area[2]
                property real ah: height * page.area[3]
                Behavior on ax { NumberAnimation { duration: page.motion ? 380 : 0; easing.type: Easing.OutCubic } }
                Behavior on ay { NumberAnimation { duration: page.motion ? 380 : 0; easing.type: Easing.OutCubic } }
                Behavior on aw { NumberAnimation { duration: page.motion ? 380 : 0; easing.type: Easing.OutCubic } }
                Behavior on ah { NumberAnimation { duration: page.motion ? 380 : 0; easing.type: Easing.OutCubic } }
                readonly property color shade: Qt.rgba(0, 0, 0, 0.55)
                Rectangle { x: 0; y: 0; width: parent.width; height: mark.ay; color: mark.shade }
                Rectangle { x: 0; y: mark.ay + mark.ah; width: parent.width; height: parent.height - y; color: mark.shade }
                Rectangle { x: 0; y: mark.ay; width: mark.ax; height: mark.ah; color: mark.shade }
                Rectangle { x: mark.ax + mark.aw; y: mark.ay; width: parent.width - x; height: mark.ah; color: mark.shade }
                Rectangle {
                    x: mark.ax - 3; y: mark.ay - 3
                    width: mark.aw + 6; height: mark.ah + 6
                    radius: 6
                    color: "transparent"
                    border.width: 2
                    border.color: Constants.primary
                }
            }
            // 修改包那一步:樣本實際匯出的工作單
            Flickable {
                id: sheet
                objectName: "tutorialWorksheet"
                anchors.fill: parent
                anchors.margins: 18
                visible: page.current.shot === ""
                clip: true
                contentHeight: sheetText.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                TextEdit {
                    id: sheetText
                    width: sheet.width - 14
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    textFormat: TextEdit.PlainText
                    text: Backend.tutorialWorksheet
                    color: Constants.inkMuted
                    font.family: Constants.codeFamily
                    font.pixelSize: 12
                }
            }
            // 點一下截圖:放大看
            MouseArea {
                anchors.fill: parent
                enabled: shot.visible
                cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                Accessible.role: Accessible.Button
                Accessible.name: qsTr("放大截圖")
                onClicked: zoom.open()
            }
        }

        // 這一步的重點
        Flickable {
            id: notes
            objectName: "tutorialText"
            anchors.top: stage.bottom
            anchors.topMargin: 18
            width: stage.width
            height: main.height - stage.height - 18
            contentHeight: notesColumn.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: notesColumn
                width: notes.width
                spacing: 10
                Row {
                    width: parent.width
                    spacing: 12
                    Txt {
                        id: stepTitle
                        text: page.current.title
                        font.pixelSize: Constants.sizeLead + 2
                        font.weight: Font.Bold
                    }
                    Txt {
                        anchors.baseline: stepTitle.baseline
                        text: page.chapters[page.current.chapter]
                        color: Constants.primary
                        font.pixelSize: Constants.sizeSmall
                    }
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: page.current.lead
                    color: Constants.inkMuted
                }
                Column {
                    width: parent.width
                    spacing: 6
                    Repeater {
                        model: page.current.points
                        delegate: Row {
                            required property string modelData
                            width: notesColumn.width
                            spacing: 10
                            Rectangle { y: 8; width: 5; height: 5; radius: 3; color: Constants.primary }
                            Txt {
                                width: parent.width - 15
                                wrapMode: Text.WordWrap
                                lineHeight: 1.35
                                text: modelData
                            }
                        }
                    }
                }
                Rectangle {
                    visible: page.current.tip !== ""
                    width: parent.width
                    height: tipText.implicitHeight + 16
                    radius: 6
                    color: Constants.raised
                    Txt {
                        id: tipText
                        x: 12; y: 8
                        width: parent.width - 24
                        wrapMode: Text.WordWrap
                        text: page.current.tip
                        muted: true
                        font.pixelSize: Constants.sizeSmall
                    }
                }
                Row {
                    spacing: 10
                    ActionButton {
                        objectName: "tutorialTry"
                        glyph: Constants.icoLink
                        primary: false
                        text: qsTr("去這一頁")
                        enabled: page.current.page === "projects" || page.current.page === "settings" || Backend.hasProject
                        onClicked: Backend.setPage(page.current.page)
                    }
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: page.current.page !== "projects" && page.current.page !== "settings" && !Backend.hasProject
                        text: qsTr("要先打開一個專案(可以先打開樣本專案)。")
                        color: Constants.medium
                        font.pixelSize: Constants.sizeSmall
                    }
                }
            }
        }
    }

    // 放大的截圖:點一下關掉
    Popup {
        id: zoom
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: parent ? parent.width - 80 : 0
        height: width / 1.6
        modal: true
        padding: 0
        background: Rectangle { color: Constants.card; radius: 10; border.width: 1; border.color: Constants.line }
        Image {
            anchors.fill: parent
            anchors.margins: 1
            source: shot.source
            fillMode: Image.PreserveAspectFit
            smooth: true
            mipmap: true
        }
        MouseArea {
            anchors.fill: parent
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("關閉放大的截圖")
            onClicked: zoom.close()
        }
    }
}
