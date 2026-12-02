# 隱私說明

Argus 隱私說明

存在哪裡
- 檢測紀錄、問題、標記、修改紀錄、設定、異常紀錄都存在這台電腦的使用者資料夾(Windows:%LOCALAPPDATA%\CodeReviewApp;macOS:~/Library/Application Support/CodeReviewApp;Linux:~/.local/share/CodeReviewApp)。AI 金鑰在 Windows 加密存在同一個資料夾,在 macOS、Linux 存在系統鑰匙圈。
  設定了共用資料庫(CODEREVIEW_DB_URL)時,紀錄存在那個資料庫。
- AI 的金鑰(每個服務一把)用 Windows 的 DPAPI 加密,只有同一個 Windows 帳號解得開。

會送出什麼
- 只有在你選了「標準」以上的檢測方式、或用了問答、主管摘要時,程式碼才會送到你在設定裡選的 AI 服務
  (Claude 送到 Anthropic;OpenAI、Gemini 這類其他服務送到那個服務的網址)。
  送出之前會遮掉看得出來的金鑰、密碼與個資;送了哪些檔案、多少位元組、遮了幾處,都記在稽核紀錄與費用頁。
- 設定成「只用這台電腦上的模型」、或使用 Ollama、LM Studio 這類在本機的服務時,程式碼不會離開這台電腦。
- 檢查新版本:啟動後一天最多一次,向 GitHub(api.github.com)讀最新正式版的版本資訊;「立即檢查更新」也一樣。不會送出任何專案內容或個人資料(GitHub 看得到這台電腦的 IP 位址,和打開網頁一樣)。可以在「設定 → 關於與維護」關掉自動檢查;離線模式(CODEREVIEW_OFFLINE)不會檢查。Argus 不會自動下載或安裝任何東西。
- Argus 不收集使用統計,也沒有自動回報。異常紀錄只存在這台電腦;要給別人看時,用「匯出診斷包」自己決定要不要給。

被檢測的專案
- 只讀取,不修改;檢測前後會用雜湊值核對。
- 實測以上的檢測、測試頁、功能地圖的介面會執行專案的程式(在副本、另一個行程裡),第一次之前會問你是否信任這個專案。
