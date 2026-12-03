pragma Singleton
import QtQuick
import "IconMap.js" as IconMap
import "Singulars.js" as Singulars

// 設計代號(design tokens)。顏色、字型、間距、動畫都從這裡取,不要在畫面檔裡寫死。
//
// 設計概念:黑底上的程式碼健檢報告。純黑的底,靠一階一階變亮的石墨色分層(深色主題的層次來自較亮的表面,不用陰影);
// 整個介面只有一個會發亮的顏色(訊號青),狀態色只代表狀態。一頁只有一個大數字,判定用一枚印章。
QtObject {
    readonly property int width: 1440
    readonly property int height: 900

    // ---- 底色:純黑往上的石墨色階 ----
    // 產品名稱(視窗標題、側欄)。要改名字改這裡和 src/codereview/__init__.py 的 APP_NAME
    readonly property string appName: "Argus"
    readonly property string appSubtitle: "Code Intelligence"
    readonly property color bg: "#000000"          // 視窗與側欄
    readonly property color card: "#0D0E10"        // 報告紙
    readonly property color raised: "#17191C"      // 紙上的區塊:輸入框、程式片段、表頭
    readonly property color hover: "#1E2125"
    readonly property color selected: "#282C32"
    readonly property color line: "#25282D"        // 只用在真的需要分隔的地方
    readonly property color codeBg: "#08090A"
    readonly property color rail: "#000000"
    readonly property color track: "#17191C"       // 分段切換的底
    readonly property color thumb: "#2C3037"       // 分段切換選到的那一段、側欄的選取底色
    readonly property color scrim: "#B3000000"     // 對話框後面的遮罩

    // ---- 五個墨色 ----
    readonly property color ink: "#F3F4F6"         // 內文
    readonly property color inkMuted: "#A7ADB6"    // 次要
    readonly property color inkFaint: "#6E7580"    // 提示、座標軸、停用
    readonly property color inkGhost: "#454A52"    // 佔位
    readonly property color codeInk: "#D5DAE1"

    // ---- 一個會發亮的操作色:訊號青 ----
    readonly property color primary: "#4FD8EB"
    readonly property color primaryStrong: "#8BE9F5"
    readonly property color primarySoft: "#0F2B31"
    readonly property color primaryText: "#00181C"
    readonly property color focus: "#8BE9F5"

    // ---- 狀態色只代表狀態:紅字是異常 ----
    readonly property color critical: "#FF5148"
    readonly property color high: "#FF9838"
    readonly property color medium: "#F2C230"
    readonly property color low: "#7F97B5"
    readonly property color ok: "#3DD68C"

    // 立體網狀圖:節點與連線。問題連線用桃紅與紫,和嚴重度的紅橘黃分得開
    // ---- 圖與 3D 場景的顏色(元件裡不寫死顏色,都從這裡拿)----
    readonly property color white: "#FFFFFF"         // 3D 場景裡最亮的點與線(選到的、正在走的)
    readonly property color glow: "#EAFBFF"          // 3D 場景裡發光的節點、箭頭與雙向線
    readonly property color violet: "#B48CFF"        // 關係線:用到它的(往回);功能地圖的相關畫面
    readonly property color linkOut: "#FF9938"       // 關係線:它用到的(往外)
    readonly property color contextMuted: "#4A5260"  // 只是上下游、沿用上一次結果的模組與檔案
    readonly property color nodeDefault: "#5A93F2"   // 關係圖上沒有分類的節點
    readonly property color linkCalls: "#62C8FF"     // 網狀圖:呼叫的線
    readonly property color linkData: "#7CF29A"      // 網狀圖:資料的線
    readonly property color linkBoth: "#C79BFF"      // 網狀圖:同時有呼叫與資料的線
    readonly property color lowBright: "#D5DCE8"     // 黑色背景的圖上「低」風險的顏色(比 low 亮,看得清楚)
    readonly property color deepSpace: "#05070B"     // 功能地圖的截圖與介面底色
    readonly property color blue: "#3D8BFF"          // 關係圖:函式
    readonly property color tableYellow: "#FFD23F"   // 關係圖:資料表
    readonly property color cyanSoft: "#6FD8FF"      // 網狀圖:檔案的細胞、資料夾的外殼
    readonly property color skyPale: "#A9D4FF"       // 3D 背景星點與沒亮起的線
    readonly property color nebulaBlue: "#0A2C6E"    // 3D 背景的星雲(藍)
    readonly property color nebulaViolet: "#2A1A6E"  // 3D 背景的星雲(紫)
    readonly property color vignette: "#E6000000"      // 3D 畫面四周壓暗
    readonly property color fillLight: "#5C9BFF"     // 3D 場景的補光
    readonly property color starFrom: "#1B3C96"      // 3D 背景星點的顏色範圍(暗)
    readonly property color starTo: "#5F93F2"        // 3D 背景星點的顏色範圍(亮)
    readonly property color cellDim: "#0A1424"       // 3D 圖上變暗(不在範圍內)的節點
    readonly property color tagBg: "#B30B1220"         // 3D 圖上名稱標籤的底
    readonly property color glass: "#D1080A0F"         // 浮在圖上的面板(半透明黑)
    readonly property color ambient3d: "#12141C"     // 3D 場景的環境光
    readonly property color chipOn: "#1FFFFFFF"        // 圖上的篩選標籤:選到的底
    readonly property color chipHover: "#0FFFFFFF"     // 圖上的篩選標籤:滑過的底
    readonly property color chipIdle: "#0AFFFFFF"      // 圖上的篩選標籤:平常的底
    readonly property color tableBase: "#7AB4FF"     // 資料庫結構圖:被依賴的基礎表
    readonly property color tablePlain: "#4C86E8"    // 資料庫結構圖:一般的表
    readonly property color tileEmpty: "#1A2333"     // 樹狀地圖:沒有資料或沒有問題的格子
    readonly property color panelDeep: "#F500030A"     // 檢測中的大圖與小視窗的底
    readonly property color glassLight: "#B2080A0F"    // 浮在圖上的小按鈕
    readonly property color cyanBright: "#38D6F0"    // 功能地圖:選到的畫面與關係的外框
    readonly property color slate: "#8C99B3"         // 沿用上一次結果的模組、檔案的底
    readonly property color slateLight: "#9EADC7"    // 範圍圖的格線
    readonly property color panelInk: "#080D14"      // 浮在圖上的深色面板(加上透明度用)
    readonly property color panelInkDeep: "#05080D"  // 浮在圖上最深的面板(加上透明度用)
    readonly property color glassInk: "#080A0F"      // 浮在圖上的玻璃面板(加上透明度用)
    readonly property color lightSky: "#8CB3F2"      // 關係圖的主光
    readonly property color ambientRel: "#1A1C26"    // 關係圖的環境光
    // 設計代號加上透明度(0 到 1):半透明的底、外框、光暈都用這個,不寫死 Qt.rgba
    function alpha(base, amount) {
        return Qt.rgba(base.r, base.g, base.b, amount)
    }
    readonly property color tileGood: "#1F7A52"      // 樹狀地圖:覆蓋率 90% 以上
    readonly property color tileFair: "#8A7A1E"      // 樹狀地圖:覆蓋率 60% 到 90%
    readonly property color tileWeak: "#A85A1E"      // 樹狀地圖:覆蓋率 30% 到 60%
    readonly property color tileBad: "#A8322C"       // 樹狀地圖:覆蓋率不到 30%
    readonly property color tileLow: "#5C6B85"       // 樹狀地圖:只有低風險的問題
    readonly property color tileOn: "#27344A"        // 樹狀地圖:滑鼠指著、沒有問題的格子
    readonly property color tileFocus: "#55A7ADB6"     // 樹狀地圖:選到的格子的外框
    readonly property color space: "#00020A"
    readonly property color nodeIdle: "#1B3350"
    readonly property color nodeClean: "#46A6FF"
    readonly property color linkNormal: "#2F9BFF"
    readonly property color linkMesh: "#17C3F2"
    readonly property color linkCycle: "#FF4FB6"
    readonly property color linkRisk: "#FF8A4C"

    // ---- 第 23 輪:圖與 3D 場景剩下的顏色(值和原本一樣,集中在這裡)----
    readonly property color panelGlass: "#F7080D14"       // 網狀圖的線條設定面板底色
    readonly property color tipGlass: "#F20B0F18"         // 圖上的說明框底色(網狀圖、風險矩陣)
    readonly property color labelGlass: "#D9060A14"       // 樹狀地圖的資料夾名稱底色
    readonly property color tagChosen: "#D9102A3A"        // 資料流立體圖:選到的標籤底色
    readonly property color taintedText: "#FF9C96"        // 資料流立體圖:受外部輸入影響的名稱
    readonly property color thumbBg: "#0B0E13"            // 功能地圖:畫面縮圖的底色
    readonly property color checkInk: "#04161A"           // 勾選框裡的勾
    readonly property color busyGold: "#FFC53D"           // 標誌:正在檢測時的顏色
    readonly property color matrixBg: "#0A0D13"           // 依賴矩陣:底色
    readonly property color matrixLower: "#120E10"        // 依賴矩陣:左下方(不該有東西的區域)
    readonly property color matrixSelf: "#2A3140"         // 依賴矩陣:對角線(自己)
    readonly property color coreGlow: "#19B8FF"           // 網狀圖:球心的光
    readonly property color innerFrame: "#4D6BFF"         // 網狀圖:內層的細線
    readonly property color followGlow: "#7FE9FF"         // 網狀圖:跟隨檢測時發光的節點
    readonly property color shellPale: "#9FB4D6"          // 網狀圖:檔案的外殼(不分顏色時)
    readonly property color dustFrom: "#3C6CE0"           // 網狀圖:背景星塵(從)
    readonly property color looseRing: "#8A93A6"          // 資料庫立體圖:沒有關聯的資料表
    readonly property color tableDim: "#0C1626"           // 資料庫立體圖:離得遠的資料表
    readonly property color lightCool: "#6FA8FF"          // 3D 場景:冷色的方向光
    readonly property color lightCyan: "#7FE7F5"          // 3D 場景:中心的點光源
    readonly property color lightWarm: "#FFF3E6"          // 3D 場景:暖色的主光
    readonly property color lightFill: "#5FD8FF"          // 3D 場景:天藍色的補光(資料庫立體圖)
    // 網狀圖的顏色階梯:依賴它的檔案越多越往右(字串,給 Qt.color() 與漸層用)
    readonly property var depRamp: ["#2A3BFF", "#00A8FF", "#19F5C1", "#FFF6A8"]
    // 關係圖:每一種節點的顏色,與離中心第幾層的顏色
    readonly property var relationKinds: ({ "screen": "#B67CFF", "action": "#FF7A2F", "function": blue, "module": "#A3AEBD",
                                            "table": tableYellow, "data": "#2EE59D" })
    readonly property var relationHops: [white, "#38D5F0", "#A47BFF", "#F5A623", ok, "#FF6B9A"]
    // 網狀圖的線:可以選的顏色,與每一種線預設的顏色
    readonly property var lineSwatches: ["#2F9BFF", "#62C8FF", "#7CF29A", "#C79BFF", "#FF4FB6", "#FF8A4C", "#FFD23F", "#FFFFFF"]
    readonly property var lineDefaults: ({ "import": "#2F9BFF", "cycle": "#FF4FB6", "risk": "#FF8A4C", "data": "#7CF29A",
                                           "both": "#C79BFF", "calls": "#62C8FF", "frame": "#17C3F2" })

    // 五種檢測方式各一個顏色:越深入越偏紫
    function modeColor(mode) {
        return mode === "quick" ? "#7F97B5" : mode === "dynamic" ? "#3DD68C" : mode === "standard" ? "#4FD8EB"
             : mode === "deep" ? "#6E8BFF" : mode === "full" ? "#B48CFF" : "#7F97B5"
    }
    function severityColor(level) {
        return level === "critical" ? critical
             : level === "high" ? high
             : level === "medium" ? medium
             : low
    }

    // 修改流程的狀態:待處理、修改中、等重新檢測、需要延伸、已解決
    readonly property color phaseFollow: "#FFB454"
    readonly property color phasePlan: "#9B8CFF"
    readonly property color phaseDo: "#4FD8EB"
    readonly property color phaseCheck: "#F08CFF"
    readonly property color phaseAct: "#3DD68C"
    function phaseColor(phase) {
        return phase === "do" ? phaseDo : phase === "check" ? phaseCheck : phase === "act" ? phaseAct : phasePlan
    }
    function phaseLetter(phase) {
        return phase === "do" ? "2" : phase === "check" ? "4" : phase === "act" ? "✓" : "1"
    }

    function severityLabel(level) {
        return level === "critical" ? qsTr("嚴重") : level === "high" ? qsTr("高")
             : level === "medium" ? qsTr("中") : qsTr("低")
    }

    function scoreColor(score) {
        return score >= 80 ? ok : score >= 60 ? medium : score >= 40 ? high : critical
    }

    // 評級 A 到 E 的顏色;只有分數時(歷史清單)用分數換算評級
    function gradeColor(letter) {
        return letter === "A" ? ok : letter === "B" ? "#8BE9F5" : letter === "C" ? medium : letter === "D" ? high : critical
    }
    function gradeLetter(score) {
        return score >= 90 ? "A" : score >= 75 ? "B" : score >= 60 ? "C" : score >= 40 ? "D" : "E"
    }

    function scoreWord(score) {
        return score >= 80 ? qsTr("狀況良好") : score >= 60 ? qsTr("需要留意")
             : score >= 40 ? qsTr("風險偏高") : qsTr("需要立刻處理")
    }

    function gateColor(result) {
        return result === "fail" ? critical : result === "warn" ? high : ok
    }

    // 模組風險(加權問題分數)對應的顏色
    function riskColor(risk) {
        return risk >= 10 ? critical : risk >= 5 ? high : risk >= 2 ? medium : risk > 0 ? low : ok
    }

    // 把顏色變暗:和報告紙的底色混合,得到不透明的深色(不透明才不會疊出髒色)
    function tint(base, amount) {
        return Qt.rgba(card.r + (base.r - card.r) * amount, card.g + (base.g - card.g) * amount,
                       card.b + (base.b - card.b) * amount, 1)
    }

    // ---- 立體網狀圖的檢視設定:所有顯示這張圖的地方共用(改了一個地方,其他地方跟著變)----
    property real graphSpread: 5                    // 散開的程度,1 到 40;5 是標準
    property bool graphCells: true                  // 顯示函式節點
    property bool graphTint: true                   // 檔案節點上顏色
    property bool graphNames: false                 // 顯示名稱
    property int graphLinksPerPair: 2               // 同一對檔案之間最多畫幾條函式連線
    // 網狀圖的線(總覽與架構圖共用):要顯示哪幾種、各用什麼顏色、最多畫幾條、選到檔案時是不是只看它的線
    //   import 匯入關係、cycle 循環依賴、risk 通往高風險檔案、data 只有資料流、both 匯入加資料流、calls 函式呼叫、frame 球面的外框
    property var graphLineKinds: ({ "import": true, "cycle": true, "risk": true, "data": true, "both": true, "calls": true, "frame": true })
    property var graphLineColors: ({ "import": "#2F9BFF", "cycle": "#FF4FB6", "risk": "#FF8A4C", "data": "#7CF29A",
                                     "both": "#C79BFF", "calls": "#62C8FF", "frame": "#17C3F2" })
    property int graphLineLimit: 0                  // 0:全部;其他:只畫最重要的這麼多條(兩端被依賴越多越重要)
    property bool graphLineFocus: false             // 選到或指著一個檔案時,只畫它的線

    // ---- 字型:一個家族。微軟正黑體有獨立的一般與粗體字檔;
    //      不要換成可變字型的中文字(例如 Noto Sans TC 的 VF 檔),Qt Quick 在 Windows 畫它的粗體會殘缺。
    //      數字用 Bahnschrift(DIN 風格、等寬數字),只用在分數與統計數字。等寬字只用在程式碼與路徑。
    //      macOS、Linux 沒有這些字型:換成系統內建、同樣用途的字型(找不到時 Qt 會自己找替代的)。
    readonly property bool onWindows: Qt.platform.os === "windows"
    readonly property string textFamily: onWindows ? "Microsoft JhengHei UI"
                                                   : Qt.platform.os === "osx" ? "PingFang TC" : "Noto Sans CJK TC"
    readonly property string numberFamily: onWindows ? "Bahnschrift"
                                                     : Qt.platform.os === "osx" ? "Helvetica Neue" : "DejaVu Sans"
    readonly property string codeFamily: onWindows ? "Cascadia Mono"
                                                   : Qt.platform.os === "osx" ? "Menlo" : "DejaVu Sans Mono"
    // 圖示:Windows 用系統的 Segoe Fluent Icons;其他系統用一起打包的 Phosphor Icons(字碼換算見 IconMap.js)
    property FontLoader iconFont: FontLoader { source: Qt.platform.os === "windows" ? "" : Qt.resolvedUrl("fonts/Phosphor.ttf") }
    readonly property string iconFamily: onWindows ? "Segoe Fluent Icons" : (iconFont.name || "Phosphor")
    function iconGlyph(glyph) {
        return onWindows || !glyph ? glyph : (IconMap.phosphor[glyph] || glyph)
    }

    readonly property int sizeTiny: 12
    readonly property int sizeSmall: 13
    readonly property int sizeBody: 14
    readonly property int sizeLead: 16
    readonly property int sizeTitle: 20
    readonly property int sizeHero: 26
    readonly property int sizeScore: 104

    // ---- 間距與形狀 ----
    readonly property int gap: 8
    readonly property int pad: 24                  // 報告紙的內距
    readonly property int gutter: 16               // 紙與紙之間
    readonly property int side: 28                 // 頁面左右邊界
    readonly property int sidebarWidth: 256
    readonly property int headerHeight: 116
    readonly property int radius: 8
    readonly property int cardRadius: 14
    readonly property int rowPad: 12

    // ---- 動畫(依 stageshow 的 motion 規則)----
    // 1. 每個動作都有原因:使用者操作,或檢測完成。停住之後就不再動(不閃爍、不循環)。
    // 2. 只有兩條曲線。travel:從一個位置移到另一個位置(起步、行進、輕輕到位)。
    //    arrive:從無到有地出現。兩條都是 BezierSpline。
    // 3. 操作的回饋要快(約 150ms);只有「檢測完成」這種要讓人看清楚的時刻才放慢。
    // 4. 內容更換時是移動,不是硬切:換頁只淡入內容並上移 8px,外框不動;數字用滾動的;選取的底色用滑的。
    // 5. 一組東西依閱讀順序錯開 60ms 進場。
    // 系統關閉動畫(Backend.reduceMotion)時,所有長度改成 0。
    readonly property var travelCurve: [0.45, 0, 0.1, 1, 1, 1]
    readonly property var arriveCurve: [0.25, 0.8, 0.25, 1, 1, 1]
    readonly property int quick: 150               // 操作回饋、選取底色
    readonly property int travel: 320              // 位置移動
    readonly property int swap: 200                // 換頁
    readonly property int arrive: 800              // 檢測完成的登場
    readonly property int stagger: 60
    readonly property int rise: 8
    readonly property int nudge: 8                 // 舊名稱,等同 rise
    readonly property int reveal: 800
    readonly property int easeTravel: Easing.InOutCubic     // 舊名稱:沒辦法用 BezierSpline 的地方才用
    readonly property int easeArrive: Easing.OutCubic

    // ---- 圖示:全部來自 Segoe Fluent Icons 同一套,同一個粗細 ----
    // ---- 分頁、側邊欄、設定子頁的圖示。一個功能一個圖示,整個程式不重複 ----
    readonly property string icoTabLaunch: "\uEC4A"       // 檢測台:儀表
    readonly property string icoTabOverview: "\uE80F"     // 總覽:房子
    readonly property string icoTabFindings: "\uEBE8"     // 問題:蟲
    readonly property string icoTabChecks: "\uE9D5"       // 檢查項目:打勾的清單
    readonly property string icoTabArchitecture: "\uF003" // 架構圖:節點相連
    readonly property string icoTabDataflow: "\uE8AB"     // 資料流:來回的箭頭
    readonly property string icoTabDatabase: "\uEE94"     // 資料庫:圓柱
    readonly property string icoTabTrial: "\uE9D9"        // 測試:波形
    readonly property string icoTabTrust: "\uE7EF"        // 可信度:帶盾牌的卡片
    readonly property string icoTabAsk: "\uE8F2"          // 問答:兩個對話框
    readonly property string icoTabHistory: "\uE81C"      // 歷史:倒轉的時鐘
    readonly property string icoTabUsage: "\uE8C7"        // 費用:卡片
    readonly property string icoTabProject: "\uE9E9"      // 專案設定:滑桿
    readonly property string icoRunTrial: ""       // 用模擬資料執行:圓圈裡的播放
    readonly property string icoTable: "\uE80A"           // 專案管制表:表格
    readonly property string icoKnowledge: "\uE82D"       // 知識庫:書
    readonly property string icoPaneClose: "\uE8A0"       // 收起側邊欄
    readonly property string icoPaneOpen: "\uE89F"        // 展開側邊欄
    readonly property string icoInfo: "\uE946"            // 說明:圓圈裡的 i
    readonly property string icoSetAi: "\uE950"           // 設定:AI(晶片)
    readonly property string icoSetData: "\uE72E"         // 設定:資料與隱私(鎖)
    readonly property string icoSetScore: "\uE8EF"        // 設定:評分(計算機)
    readonly property string icoSetSystem: "\uEA86"       // 設定:系統架構(拼圖)
    readonly property string icoSetFlow: "\uE81E"         // 設定:檢測流程(疊層)
    readonly property string icoSetIncident: "\uE783"     // 設定:異常紀錄
    readonly property string icoSetRelease: "\uE7C3"      // 設定:版本紀錄
    readonly property string icoSetAbout: "\uE897"        // 設定:關於與維護
    // 介面語言(Screen01 綁 Backend.language)。後端送來的短標籤(嚴重度、狀態、檢測方式…)用 tx() 翻譯;
    // 讀 language 讓換語言時這些繫結重算。翻譯在 "Backend" 情境,由 tools/i18n.py 產生
    property string language: "zh_TW"
    // 清單項目之間的分隔:中文、日文用頓號,其他語言用逗號(讀 language:換語言時重算)
    readonly property string listSep: language.length >= 0 ? qsTr("、") : "、"
    // 兩段已經翻好的文字接在一起:前一段用英文句點、冒號等結尾,後一段開頭也不是中日韓文字時中間空一格
    // (中文「。」後面直接接;英文不空格會變成「first.Since」)
    function joinText(a, b) {
        if (!a || !b)
            return (a || "") + (b || "")
        var gap = /[!-~]$/.test(a) && !/^[\s　-鿿가-힯＀-￯]/.test(b)
        return a + (gap ? " " : "") + b
    }
    function tx(text) {
        return language.length >= 0 && text ? qsTranslate("Backend", text) : (text || "")
    }
    // 英文的單複數:「1 + 複數名詞」換成單數,緊接的動詞跟著換(「1 items need attention」→「1 item needs attention」)。
    // 「%1 個檔案」的英文是「%1 files」:數字是 1 時要單數。表和後端的 sentences.PLURAL_* 是同一份(測試比對)。
    // 這三張表只在英文介面作用(法、德、西、葡見 Singulars.js);讀 language 讓換語言時重算
    readonly property var pluralNouns: {"items": "item", "rounds": "round", "places": "place", "paths": "path", "issues": "issue", "files": "file", "lines": "line", "functions": "function", "findings": "finding", "checks": "check", "scans": "scan", "tasks": "task", "batches": "batch", "entries": "entry", "tables": "table", "columns": "column", "modules": "module", "keys": "key", "rows": "row", "sets": "set", "cases": "case", "points": "point", "days": "day", "seconds": "second", "minutes": "minute", "hours": "hour", "versions": "version", "records": "record", "answers": "answer", "tools": "tool", "routes": "route", "buttons": "button", "dependencies": "dependency", "kinds": "kind", "characters": "character", "parameters": "parameter", "imports": "import", "matches": "match", "references": "reference", "notes": "note", "sources": "source", "times": "time", "packs": "pack", "categories": "category", "classes": "class", "tests": "test", "rules": "rule", "risks": "risk", "results": "result", "projects": "project", "steps": "step", "changes": "change", "packages": "package", "services": "service", "comments": "comment", "languages": "language", "values": "value", "commits": "commit", "nodes": "node", "links": "link", "errors": "error", "warnings": "warning", "bugs": "bug", "methods": "method", "candidates": "candidate", "positives": "positive", "words": "word", "fields": "field", "folders": "folder", "calls": "call", "callers": "caller", "cells": "cell", "edges": "edge", "branches": "branch", "ones": "one", "screens": "screen", "pages": "page", "agents": "agent", "reports": "report", "databases": "database", "queries": "query", "statements": "statement", "workers": "worker", "chunks": "chunk", "tokens": "token", "requests": "request", "exports": "export", "marks": "mark"}
    readonly property var pluralModifiers: ["new", "open", "unresolved", "critical", "high", "high-risk", "medium", "low", "or", "and", "code", "old", "unchanged", "changed", "related", "more", "other", "unmarked", "imported", "overdue", "accepted", "independent", "built-in", "applicable", "problematic", "safe", "test", "public", "matching", "fix", "pack", "rule", "review", "detection", "false", "missed", "skipped", "serious", "confirmed", "different", "similar", "dangerous", "python", "mock", "AI", "Python", "TODO", "FIXME", "foreign", "dependent", "duplicate", "unused", "empty"]
    readonly property var pluralVerbs: {"have": "has", "are": "is", "were": "was", "need": "needs", "differ": "differs", "depend": "depends", "match": "matches", "use": "uses", "give": "gives", "do": "does", "appear": "appears", "remain": "remains", "reach": "reaches", "call": "calls", "point": "points", "fail": "fails", "exceed": "exceeds", "look": "looks", "show": "shows", "stay": "stays", "affect": "affects"}
    readonly property var pluralPattern: new RegExp("(^|[^\\w.,/\\-])1((?:\\s(?:" + pluralModifiers.join("|") + "))*)\\s("
        + Object.keys(pluralNouns).sort(function(a, b) { return b.length - a.length }).join("|") + ")\\b(\\s(?:"
        + Object.keys(pluralVerbs).join("|") + ")\\b)?", "g")
    // 法文、德文、西班牙文、葡萄牙文用 Singulars.js 的表(R1-1);其他語言原樣
    function plural(text) {
        if (text === undefined || text === null || text === "")
            return ""
        if (language !== "en")
            return Singulars.singular(String(text), language)
        if (String(text).indexOf("1") < 0)
            return String(text)
        return String(text).replace(pluralPattern, function(all, before, mods, noun, verb) {
            return before + "1" + mods + " " + pluralNouns[noun] + (verb ? " " + pluralVerbs[verb.trim()] : "")
        })
    }
    // 清單的一列用鍵盤操作:Enter 等於點這一列;上下鍵移到上一列、下一列(焦點跟著移,外框看得到)。
    // view 是 ListView(沒有的話,例如 Column 裡的 Repeater,就沿著 Tab 的順序移)。回傳有沒有處理這個按鍵。
    function rowKeys(event, item, view, index) {
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            item.clicked()
            return true
        }
        var step = event.key === Qt.Key_Down ? 1 : event.key === Qt.Key_Up ? -1 : 0
        if (step === 0)
            return false
        var target = null
        if (view && view.count !== undefined) {
            var next = Math.max(0, Math.min(view.count - 1, index + step))
            view.positionViewAtIndex(next, ListView.Contain)
            target = view.itemAtIndex(next)
        } else {
            target = item.nextItemInFocusChain(step > 0)
        }
        if (target) {
            target.forceActiveFocus(step > 0 ? Qt.TabFocusReason : Qt.BacktabFocusReason)
            revealInFlickable(target)
        }
        return true
    }
    // 圖上的點或方塊(不是按鈕的元件):Enter 或空白鍵做 action,方向鍵換到上一個或下一個。回傳有沒有處理這個按鍵
    function pointKeys(event, item, action) {
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
            action()
            return true
        }
        var step = (event.key === Qt.Key_Down || event.key === Qt.Key_Right) ? 1
                 : (event.key === Qt.Key_Up || event.key === Qt.Key_Left) ? -1 : 0
        if (step === 0)
            return false
        var target = item.nextItemInFocusChain(step > 0)
        if (target)
            target.forceActiveFocus(step > 0 ? Qt.TabFocusReason : Qt.BacktabFocusReason)
        return true
    }
    // 唯讀的捲動區用鍵盤捲:上下鍵一小段、PageUp/PageDown 一頁、Home/End 到頭尾。回傳有沒有處理這個按鍵
    function scrollKeys(event, area) {
        var page = Math.max(40, area.height - 60), step = 60
        var top = 0, bottom = Math.max(0, area.contentHeight - area.height)
        var target = event.key === Qt.Key_Down ? area.contentY + step
                   : event.key === Qt.Key_Up ? area.contentY - step
                   : event.key === Qt.Key_PageDown ? area.contentY + page
                   : event.key === Qt.Key_PageUp ? area.contentY - page
                   : event.key === Qt.Key_Home ? top
                   : event.key === Qt.Key_End ? bottom : NaN
        if (isNaN(target))
            return false
        area.contentY = Math.max(top, Math.min(bottom, target))
        return true
    }
    // 鍵盤把焦點移到捲動區外面的東西時,把它捲進畫面(不然按 Tab 焦點跑到看不見的地方)
    function revealInFlickable(item) {
        var area = item ? item.parent : null
        while (area && !(area.contentY !== undefined && area.flick !== undefined && area.contentItem))
            area = area.parent
        if (!area || area.height <= 0)
            return
        var at = item.mapToItem(area.contentItem, 0, 0).y
        var top = area.contentY, bottom = area.contentY + area.height
        if (at < top)
            area.contentY = Math.max(0, at - 12)
        else if (at + item.height > bottom)
            area.contentY = Math.max(0, Math.min(area.contentHeight - area.height, at + item.height - area.height + 12))
    }
    property string settingsRequest: ""                    // 別的地方要打開設定的某個子分頁(例如左下角的版本)
    readonly property string icoCode: "\uE943"            // 看程式碼
    readonly property string icoTimeline: "\uE8BC"        // 檢測過程:條列
    readonly property string icoFocus: "\uE7B5"           // 正在處理:追蹤
    readonly property string icoBranch: "\uEA3C"          // \u7BC4\u570D:\u9019\u500B\u5206\u652F\u6539\u4E86\u7684(\u5206\u5C94)
    readonly property string icoSwap: "\uE895"         // \u4EA4\u63DB:\u5927\u5716\u8207\u5C0F\u8996\u7A97\u5C0D\u8ABF
    readonly property string icoLegend: "\uE8EC"          // 圖例:標籤
    readonly property string icoGraph: ""
    readonly property string icoSettings: ""
    readonly property string icoFolder: ""
    readonly property string icoPlay: ""
    readonly property string icoCancel: ""
    readonly property string icoSearch: ""
    readonly property string icoExport: ""
    readonly property string icoCopy: ""
    readonly property string icoOpen: ""
    readonly property string icoShield: ""
    readonly property string icoCheck: ""
    readonly property string icoWarning: ""
    readonly property string icoReport: ""
    readonly property string icoUp: ""
    readonly property string icoDown: ""
    readonly property string icoNext: ""
    readonly property string icoChevronDown: ""
    readonly property string icoChat: ""
    readonly property string icoSend: ""
    readonly property string icoKey: ""
    readonly property string icoLink: ""
    readonly property string icoAdd: ""
    readonly property string icoDelete: ""
    readonly property string icoMore: ""
    readonly property string icoAll: ""
    readonly property string icoSave: "\uE74E"               // 儲存
    readonly property string icoRefresh: "\uE72C"            // 重新整理、重新抽樣
    readonly property string icoReset: "\uE777"              // 恢復預設、還原、重新開始
    readonly property string icoCloud: "\uE753"              // 檢查新版本
    readonly property string icoZoomIn: "\uE8A3"             // 放大
    readonly property string icoZoomOut: "\uE71F"            // 縮小
    readonly property string icoZoom: "\uE71E"               // 回到 100%
    readonly property string icoFit: "\uE9A6"                // 符合畫面、回到全景
    readonly property string icoClearSelection: "\uE8E6"     // 清除選取
    readonly property string icoPriority: "\uE8D0"           // 挑最需要的
    readonly property string icoBoxSelect: "\uE8B3"          // 框選
    readonly property string icoChevronUp: "\uE70E"          // 收起
    readonly property string icoFlag: "\uE7C1"               // 標記為誤報
    readonly property string icoAcceptRisk: "\uE8FB"         // 接受風險
    readonly property string icoWontFix: "\uE7B8"            // 不值得修改,結案
    readonly property string icoUndo: "\uE7A7"               // 取消標記、復原
    readonly property string icoCenter: "\uE707"             // 以它為中心
    readonly property string icoLines: "\uE76F"              // 線的設定
    readonly property string icoFilter: "\uE71C"             // 篩選、線少一點
    readonly property string icoNames: "\uE8D2"              // 顯示名稱
    readonly property string icoColor: "\uE790"              // 檔案顏色
    readonly property string icoCells: "\uE8A9"              // 顯示函式
    readonly property string icoSpread: "\uE740"             // 散開、放大左邊
    readonly property string icoBack: "\uE72B"               // 上一步、回去
    readonly property string icoPicture: "\uE8B9"            // 截圖
    readonly property string icoStop: "\uE71A"               // 停用
    readonly property string icoPause: "\uE769"              // 擱置
    readonly property string icoLanguage: "\uE775"           // 介面語言
    readonly property string icoKeyboard: "\uE765"           // 快捷鍵
}
