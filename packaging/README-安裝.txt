Argus 安裝說明 / Installation

【免安裝】
直接執行這個資料夾裡的 Argus.exe。

【安裝到這台電腦(建立開始功能表與桌面捷徑)】
在 install.ps1 上按右鍵,選「用 PowerShell 執行」。
或在這個資料夾開 PowerShell,執行:
  powershell -ExecutionPolicy Bypass -File .\install.ps1
程式會裝到 %LOCALAPPDATA%\Programs\Argus,不需要系統管理員權限。

【解除安裝】
執行 %LOCALAPPDATA%\Programs\Argus\uninstall.ps1。
檢測紀錄存在 %LOCALAPPDATA%\CodeReviewApp,解除安裝不會刪除;要完全移除,請自己刪掉那個資料夾。

【第一次執行時 Windows 跳出「Windows 已保護您的電腦」】
這個版本沒有程式碼簽章,所以 SmartScreen 會顯示「未知的發行者」。
按「其他資訊」再按「仍要執行」即可。

【需求】
Windows 10(1809 以上)或 Windows 11,64 位元;支援 Direct3D 11 的顯示卡。
實測、測試頁需要被檢測專案自己的執行環境(例如 Python 專案要能 import 它用到的套件)。

使用說明、授權條款、隱私說明與第三方授權在 docs 資料夾。

---
Run Argus.exe directly, or right-click install.ps1 and choose "Run with PowerShell" to install with Start menu
and desktop shortcuts (no admin rights needed). This build is not code-signed: if SmartScreen warns, click
"More info" and then "Run anyway". Scan history is kept in %LOCALAPPDATA%\CodeReviewApp.
