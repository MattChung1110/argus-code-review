# Argus 設計規範

這份規範記錄介面現在的樣子與規則,每次修改都要遵守;新增或調整的樣式要寫回這裡。
數值的唯一來源是 `ui/CodeReview/Constants.qml`,畫面檔裡不寫死顏色、字級與間距。

## 概念

黑底上的程式碼健檢報告。純黑的底,靠一階一階變亮的石墨色分層(深色主題的層次來自較亮的表面,不用陰影);
整個介面只有一個會發亮的顏色(訊號青),狀態色只代表狀態。一頁只有一個大數字。

- **主題**:只有黑色主題(使用者指定)。不提供亮色主題;
- **語言**:原文是繁體中文;简体中文與英文用翻譯檔(`ui/i18n`)。新增的介面文字一律用 `qsTr()`,
  而且要在 `ui/i18n/en.json` 補英文,`qsTr` 裡不放反斜線(用 `.arg()`)。後端送來的短標籤用 `Constants.tx()`。

## 顏色

| 用途 | 代號 | 值 |
| --- | --- | --- |
| 視窗底、側欄 | `bg` | #000000 |
| 卡片(報告紙) | `card` | #0D0E10 |
| 卡片上的區塊、輸入框 | `raised` | #17191C |
| 滑過 | `hover` | #1E2125 |
| 選取 | `selected` | #282C32 |
| 分隔線(只在真的需要分隔時) | `line` | #25282D |
| 內文 / 次要 / 提示 / 佔位 | `ink` / `inkMuted` / `inkFaint` / `inkGhost` | #F3F4F6 / #A7ADB6 / #6E7580 / #454A52 |
| 唯一的強調色(訊號青) | `primary` / `primaryStrong` / `primarySoft` | #4FD8EB / #8BE9F5 / #0F2B31 |
| 嚴重 / 高 / 中 / 低 / 正常 | `critical` / `high` / `medium` / `low` / `ok` | #FF5148 / #FF9838 / #F2C230 / #7F97B5 / #3DD68C |
| 修改流程的五個階段 | `phasePlan` `phaseDo` `phaseFollow` `phaseCheck` `phaseAct` | 見 Constants |
| 網狀圖 | `nodeClean` `linkNormal` `linkCycle` `linkRisk` … | 見 Constants |

規則:狀態色只代表狀態(嚴重度、階段);裝飾不用狀態色。半透明的底色用 `Constants.tint(顏色, 透明度)`。

## 字體與字級

- 內文:Microsoft JhengHei UI(明確指定中文字體;不用 Inter、Roboto、Arial)。數字:Bahnschrift。程式碼:Cascadia Mono。
- 字級:12 / 13 / 14(內文)/ 16 / 20(標題)/ 26 / 104(分數的大數字,一頁只有一個)。
- 文字一律 `Text.PlainText`(測試會檢查),避免被檢測的程式碼裡的字串被當成格式。

## 間距與圓角

- 間距 8 的倍數:`gap` 8、`gutter` 16(卡片之間)、`pad` 24(卡片內距)、`side` 28(頁面左右)。
- 圓角:一般元件 `radius` 8;卡片 `cardRadius` 14。小標籤用圓角 9 的膠囊。不同層級用不同圓角,不要全部一樣圓。

## 圖示

- 只用一套圖示:Windows 的 Segoe Fluent Icons(字型圖示),代號集中在 Constants 的 `ico*`。不用 emoji 當圖示。
- 一個功能一個圖示,同一個圖示不給兩個功能用(`tests/test_ui_rules.py` 會檢查)。
- 按鈕(`ActionButton`)前面一定要有圖示(`glyph`);`tests/test_evolve_run002.py` 會擋。
- 常用動作的圖示(同一個動作全程式用同一個):儲存 `icoSave`、取消與關閉 `icoCancel`、刪除與移除 `icoDelete`、
  匯出 `icoExport`、匯入與從備份還原 `icoDown`、新增 `icoAdd`、確認與套用 `icoCheck`、開始與重新檢測 `icoPlay`、
  停用 `icoStop`、重新整理 `icoRefresh`、恢復預設 `icoReset`、清除選取 `icoClearSelection`、前往問題頁 `icoTabFindings`、
  上一步 `icoBack`、下一步 `icoNext`、展開/收起 `icoChevronDown`/`icoChevronUp`、符合畫面 `icoFit`、
  標記為誤報 `icoFlag`、接受風險 `icoAcceptRisk`、不值得修改 `icoWontFix`、取消標記與復原 `icoUndo`、信任 `icoShield`、用 AI `icoSetAi`。
- 只有圖示、沒有文字的按鈕,一定要有 `Accessible.name` 與滑鼠提示。

## 快捷鍵

- 全程式的快捷鍵在 `Shortcuts.qml`,清單在 `ShortcutHelp.qml`(F1)。新增快捷鍵時兩邊都要改,也要寫進使用說明。
- 同一組按鍵不能綁兩次(Qt 兩個都不會觸發),測試會擋;頁面自己的快捷鍵(檢測台的 Ctrl+F)只在那一頁啟用。
- 頁籤的滑鼠提示寫出它的快捷鍵(Ctrl+1 到 Ctrl+9)。

## 元件

- `ActionButton`:`primary` 是這一頁最主要的動作(實心訊號青),一頁最多一個;`danger` 是刪除類。
- `Card`:報告紙,標題在左上,`note` 是右上角的小字。
- `Segmented`:幾個選項選一個;`segmentWidth` 是最小寬度,字長時自動加寬。
- `LoadingVeil`:準備中的轉圈與百分比;不知道進度時依預計秒數估計,最多停在 95%,並註明「估計」。
- `JobVeil`:背景工作(匯出、修改包、備份)右下角的進度卡;做完自己消失,期間可以照常切換頁面。
- 對話框:`Popup` + `Overlay.overlay`,遮罩 `scrim`。

## 狀態

每一頁都要有:**載入中**(LoadingVeil 或「正在…」)、**沒有資料**(說明為什麼沒有、下一步做什麼)、**錯誤**(說出原因與下一步)。

## 動效

- 有原因才動:每個動作都回應使用者的操作或資料的改變;靜止的畫面不亂動(網狀圖的脈動是例外,使用者要的)。
- 時間:回饋 150ms、移動 320ms、換頁 200ms、登場 800ms;曲線 `travelCurve`(移動)與 `arriveCurve`(到達)。
- 按下任何按鈕,側欄的晶體會閃一下(`Backend.poked`),表示收到了。
- `Backend.reduceMotion` 為真時,動畫時間設為 0。

## 禁止(避免 AI 味)

紫藍漸層、漸層文字、玻璃擬態;左側彩色邊框的圓角卡片、一整面一樣的卡片牆;Inter / Roboto / Arial 當主要字體;
emoji 當圖示、制式插圖、假頭像、假數據;沒有意義的數字與圖示堆砌;每個元件都一樣圓一樣大;每頁都是置中大標題加三欄卡片。

## 版面

- 設計尺寸 1440×900;最小要支援 1366×768(放不下的區塊可以捲動,不能重疊)。
- 側欄可以收起;頁籤在專案標題下方;一頁的主要動作在右上或卡片右下。
