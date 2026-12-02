Argus for macOS / Argus macOS 版

[Install / 安裝]
  Drag Argus.app onto the Applications folder.
  把 Argus.app 拖到「應用程式」資料夾。

[First launch / 第一次打開]
  This build is not signed with an Apple Developer ID or notarized, so macOS blocks it the first time.
  1. Open Argus once (macOS says it cannot verify the developer). Click Done / Cancel.
  2. Open System Settings > Privacy & Security, scroll down and click "Open Anyway" next to Argus.
  3. Open Argus again and confirm with "Open Anyway" (enter your password if asked).
  On macOS 14 and older you can instead Control-click (right-click) Argus.app and choose Open.
  Advanced: xattr -dr com.apple.quarantine /Applications/Argus.app

  這個版本沒有 Apple 開發者簽章與公證,第一次打開會被擋下:
  1. 先打開一次 Argus,macOS 說無法驗證開發者,按「完成」。
  2. 打開「系統設定 → 隱私權與安全性」,往下捲,在 Argus 旁邊按「仍要打開」。
  3. 再打開 Argus,按「仍要打開」(需要時輸入密碼)。
  macOS 14 以前也可以在 Argus.app 上按右鍵(Control 鍵加點按)選「打開」。

[Requirements / 需求]
  macOS 12 or newer. Apple Silicon (arm64) and Intel (x64) have separate downloads.
  macOS 12 以上。Apple 晶片(arm64)與 Intel(x64)是不同的下載檔。

AI keys you paste in Settings are stored in the macOS Keychain.
Scan history is kept in ~/Library/Application Support/CodeReviewApp.
在「設定」貼上的 AI 金鑰存在「鑰匙圈」;檢測紀錄存在 ~/Library/Application Support/CodeReviewApp。
