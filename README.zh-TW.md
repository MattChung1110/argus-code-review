# Argus(CodeReviewApp)

[English](README.md) · 繁體中文

![Argus 把自己的原始碼畫成 3D 網狀圖](docs/showcase/network-3d-zh.jpg)

[![Download Argus](https://img.shields.io/github/v/release/MattChung1110/argus-code-review?label=Download&style=for-the-badge&color=17C3F2)](#下載)

**一分鐘介紹影片**(3D 網狀圖、資料流、六種架構圖、資料庫;1080p、無聲):

https://github.com/user-attachments/assets/be9b67bf-217f-42be-bad0-9fa32599ae48

也可以下載 [MP4](docs/showcase/argus-tour.mp4),每個[發行版](https://github.com/MattChung1110/argus-code-review/releases/latest)也附上影片檔。

更多畫面(3D 網狀圖轉一圈、六種架構圖、資料流、資料庫、檢測中)在英文 README 的 [Gallery](README.md#gallery),
全部是 Argus 檢測自己的原始碼時拍的(`tools/make_showcase.py`)。

版本 0.2.1。只檢測、不修改的程式碼審查工具。選一個專案資料夾,它會:

- 畫出模組架構圖、每個函式的資料流(輸入 → 處理 → 輸出)和資料庫結構圖;
- 用規則引擎和 AI 找出 BUG、資安風險與結構問題,每個問題都附位置、原因、風險和修正建議;
- 和上一次檢測比較,告訴你哪些是新的、哪些修好了、哪些拖了很久;
- 給出健康分數、品質門檻(通過、警告、失敗)和一段給主管看的摘要。

整個過程只讀取檔案。檢測結束後會用雜湊值比對,證明每個檔案都和檢測前一模一樣。

## 下載

點檔名就會直接下載。照你的電腦選檔案:

<!-- downloads:start -->
| 你的電腦 | 下載(點檔名直接下載) |
| --- | --- |
| Windows 10(1809 以上)或 11,Intel 或 AMD | [Argus-0.2.1-windows-x64-Setup.exe](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-windows-x64-Setup.exe)(安裝程式)<br>[Argus-0.2.1-windows-x64-portable.zip](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-windows-x64-portable.zip)(免安裝版) |
| ARM 的 Windows 11(Snapdragon、Surface Pro X、Surface Pro 11) | [Argus-0.2.1-windows-arm64-Setup.exe](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-windows-arm64-Setup.exe)(安裝程式)<br>[Argus-0.2.1-windows-arm64-portable.zip](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-windows-arm64-portable.zip)(免安裝版) |
| Apple 晶片的 Mac(M1 以後) | [Argus-0.2.1-macos-arm64.dmg](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-macos-arm64.dmg)(磁碟映像檔) |
| Intel 處理器的 Mac | [Argus-0.2.1-macos-x64.dmg](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-macos-x64.dmg)(磁碟映像檔) |
| Linux x64(Ubuntu 22.04 以上、Debian 12 以上、Fedora 36 以上) | [Argus-0.2.1-linux-x64.AppImage](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-linux-x64.AppImage)(AppImage)<br>[Argus-0.2.1-linux-x64.deb](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-linux-x64.deb)(Debian/Ubuntu 套件)<br>[Argus-0.2.1-linux-x64.tar.gz](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-linux-x64.tar.gz)(壓縮檔) |
| Linux ARM64(Ubuntu 24.04 以上、裝 64 位元系統的 Raspberry Pi 5) | [Argus-0.2.1-linux-arm64.AppImage](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-linux-arm64.AppImage)(AppImage)<br>[Argus-0.2.1-linux-arm64.deb](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-linux-arm64.deb)(Debian/Ubuntu 套件)<br>[Argus-0.2.1-linux-arm64.tar.gz](https://github.com/MattChung1110/argus-code-review/releases/download/v0.2.1/Argus-0.2.1-linux-arm64.tar.gz)(壓縮檔) |

**怎麼看自己的電腦是哪一種?**
- **Windows:**設定 → 系統 → 關於 →「系統類型」。「x64 型處理器」是 x64;「ARM 型處理器」是 ARM64。
- **Mac:**蘋果選單 →「關於這台 Mac」。「晶片:Apple M…」是 Apple 晶片;「處理器:Intel」是 Intel。
- **Linux:**打開終端機,執行 `uname -m`。
  - 顯示 `x86_64` 是 x64。
  - 顯示 `aarch64` 是 ARM64。
- 不支援 32 位元的系統:Argus 用的 Qt 6 沒有 32 位元版。

全部檔案:[發行頁](https://github.com/MattChung1110/argus-code-review/releases/tag/v0.2.1)。之後的新版本:[最新版](https://github.com/MattChung1110/argus-code-review/releases/latest)。
<!-- downloads:end -->

**第一次打開**
- **Windows:**這一版還沒有程式碼簽章:跳出「Windows 已保護您的電腦」時,按「其他資訊」再按「仍要執行」。
- **macOS:**沒有 Apple 開發者簽章與公證,第一次打開會被擋下。先打開一次,再到「系統設定 → 隱私權與安全性」,在 Argus 旁邊按「仍要打開」,然後再打開一次。macOS 14 以前也可以在 Argus 上按右鍵(Control 鍵加點按)選「打開」。需要 macOS 13 以上。
- **Linux:**AppImage 要先 `chmod +x` 才能執行。打不開時請安裝 FUSE(Ubuntu 24.04:`sudo apt install libfuse2t64`;22.04:`libfuse2`),或加上 `--appimage-extract-and-run` 執行。中文、日文、韓文需要 CJK 字型,例如 `fonts-noto-cjk`。

在「設定」貼上的 AI 金鑰:Windows 加密存在本機,macOS 存在「鑰匙圈」,Linux 存在系統鑰匙圈(GNOME Keyring 或 KWallet)。沒有鑰匙圈時請改用環境變數(例如 `ANTHROPIC_API_KEY`)。

**取得更新通知**:Argus 啟動後一天最多一次到 GitHub Releases 看有沒有新版本,不送出任何資料,也不會自己安裝;有新版本時畫面右下角會提示,按「下載」就打開適合這台電腦的檔案。可以在「設定 → 關於與維護」關掉或手動檢查。想在 GitHub 收到通知,在這個儲存庫按 **Watch → Custom → Releases**,或訂閱 [發行的 RSS](https://github.com/MattChung1110/argus-code-review/releases.atom)。

每個檔案都是 GitHub 用那個系統的主機,以 [Release 流程](.github/workflows/release.yml) 從標籤的原始碼直接打包,發布前先跑過冒煙測試(檢測樣本專案、打開每一頁)。

## 從原始碼安裝

Windows:需要 Windows 10/11 與 Python 3.11 以上(建議 3.12,從 python.org 安裝)。在專案資料夾的 PowerShell 執行一次:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

它會在專案資料夾建立虛擬環境 `.venv`,照 `requirements-dev.txt` 裝好固定版本的套件(和測試過的版本一樣),再安裝 Argus 本身。
只要執行程式、不跑測試與打包的話,加上 `-Runtime`。專案資料夾的路徑請短一點(大約 80 個字以內,例如 `C:\src\argus`),除非 Windows 已經開啟長路徑支援:PySide6 有些檔案的路徑很長。之後用這行開啟桌面介面:

```powershell
.\.venv\Scripts\python.exe main.py
```

用 PyCharm 或 VS Code 時,把直譯器設成 `.venv\Scripts\python.exe`,開啟 `main.py` 按執行即可。
已經有自己的 Python 環境的話,也可以在那個環境裡執行 `python -m pip install -r requirements-dev.txt` 與 `python -m pip install --no-deps -e .`。
依賴的版本改了(`pyproject.toml`)之後,用 `python tools/pin_requirements.py` 重新產生兩個清單。

注意:桌面介面的畫面檔在原始碼資料夾的 `ui/` 裡,**不在** pip 安裝的套件裡。所以介面要從原始碼資料夾執行(`main.py`);
只用 `pip install` 安裝到別的地方時,命令列(`codereview scan …`)可以用,桌面介面要用環境變數 `CODEREVIEW_UI_DIR` 指到 `ui` 資料夾。

macOS、Linux:需要 Python 3.11 以上(建議 3.12),在專案資料夾執行:

```sh
sh scripts/setup.sh            # 加 --runtime 只裝執行需要的
.venv/bin/python main.py
```

Ubuntu、Debian 另外需要 Qt 用的系統函式庫,缺少時 `scripts/setup.sh` 會列出要裝哪些。
打包:在要打包的系統上執行 `python packaging/build.py`(PyInstaller 不能跨平台打包),產出那個系統與處理器的安裝檔;
推 `v*` 標籤時 [Release 流程](.github/workflows/release.yml) 會在 GitHub 上打包六個平台。

## 五種檢測方式

後面的包含前面的。

| 方式 | 做什麼 | 執行程式 | 需要 AI |
|------|--------|----------|---------|
| 快速 | 規則引擎、密碼外洩掃描、資料流分析、資料庫結構檢查、架構圖。只讀檔案 | 不會 | 不需要 |
| 實測 | 快速的全部,加上行為基準:在專案的副本上用固定的模擬資料執行每個函式,結果和上次不同就報。專案設定有打開的話也跑專案自己的測試 | 會,在副本上 | 不需要 |
| 標準 | 實測的全部,加上 AI 逐檔審查和 AI 寫的摘要;這次改過的行會請 AI 逐行看 | 會,在副本上 | 需要 |
| 深度 | 標準的全部,AI 另外看跨檔案的關係,並由第二個 AI 反方審查、推翻站不住腳的問題 | 會,在副本上 | 需要,費用約兩倍 |
| 完整 | 深度的全部,AI 另外替函式設計模擬資料(讓行為比對走到更多分支)、檢查處理外部請求的函式有沒有確認身分與權限 | 會,在副本上 | 需要,費用最高 |

沒改過的檔案會沿用上次的 AI 結果,不會重送。可以在「設定」訂每次檢測的 AI 費用上限。

## 檢測項目

共 130 項檢查,分三層。每一項在「檢查項目」頁都會標明這次是正常、發現幾個、不適用(附原因)還是沒有執行(附原因與安裝方式)。

| 層 | 內容 | 需要什麼 |
|----|------|----------|
| 內建 | 密碼外洩掃描;各語言的套件與鎖定檔(沒有鎖定檔、不安全的來源與依賴混淆、* 版本、安裝時執行的指令、已知被入侵的版本);各語言的危險寫法規則(SQL 字串組合、系統指令、反序列化、弱雜湊與弱亂數、停用憑證驗證、XSS、路徑、除錯模式等);放在專案裡的憑證檔(私鑰、.npmrc、.pypirc、.git-credentials、kubeconfig…);設定檔檢查(Dockerfile、docker-compose、Kubernetes、Helm、Ansible、Nginx、Apache、CloudFormation、GitHub Actions、GitLab CI、Azure Pipelines、CircleCI、Jenkinsfile、Terraform 的 AWS / Azure / GCP、Azure Bicep、OpenAPI / Swagger 規格、AndroidManifest.xml、Info.plist、Spring 的設定、`.env`);衛生檢查(合併衝突標記、TODO、重複的程式區塊、沒有測試、被太多模組依賴的模組);架構圖與循環依賴;Python 的資料流污點分析、資料庫結構、複雜度與長度 | 不用安裝任何東西 |
| 外部工具 | Ruff、Bandit、mypy、pip-audit(Python);ESLint、npm audit(JS/TS);cppcheck(C/C++);gosec(Go);Brakeman(Rails);Semgrep、gitleaks、OSV-Scanner(多語言) | 有安裝才執行,沒安裝會跳過並寫明原因 |
| AI | 邏輯、錯誤處理、資源、並行、資安、資料一致性、效能、可維護性;長檔案分段審查;深度檢測再加跨檔案分析與反方審查 | Claude、OpenAI、Gemini、Azure、Mistral、DeepSeek… 的金鑰、本機 Ollama / LM Studio,或自己新增的 OpenAI 相容服務 |

### 每種語言檢查到什麼程度

| 語言 | 內建規則 | 架構圖 | 資料流與資料庫分析 | AI 審查 | 可加裝的工具 |
|------|----------|--------|--------------------|---------|--------------|
| Python | 有 | 有 | 有 | 有 | Ruff、Bandit、mypy、pip-audit |
| JavaScript、TypeScript | 有 | 有 | 資料流,跨檔案(相對路徑的匯入) | 有 | ESLint、npm audit |
| Java、C# | 有 | 有 | 資料流,跨檔案(其他檔案的類別、注入的服務) | 有 | Semgrep |
| Go | 有 | 有 | 資料流,跨檔案(同一個 package、專案裡的套件) | 有 | gosec |
| C、C++ | 有 | 有 | 同一個檔案裡的資料流(含格式字串) | 有 | cppcheck |
| PHP | 有 | 有 | 資料流,跨檔案(require 的函式、其他檔案的類別) | 有 | Semgrep |
| Ruby | 有 | 有 | 同一個檔案裡的資料流 | 有 | Brakeman(Rails) |
| Kotlin | 有 | 有 | 資料流,跨檔案(和 Java 互通) | 有 | Semgrep |
| Rust | 有 | 有 | 同一個檔案裡的資料流 | 有 | Semgrep |
| Scala | 有 | 有 | 同一個檔案裡的資料流 | 有 | Semgrep |
| Swift | 有 | 只有檔案與函式(Swift 沒有檔案層級的匯入) | 同一個檔案裡的資料流 | 有 | Semgrep |
| Dart、Lua、Perl、Groovy(含 Jenkinsfile)、Elixir | 有 | 有 | 沒有 | 有 | Semgrep |
| Shell、PowerShell 腳本(含用 #! 指定直譯器、沒有副檔名的) | 有(下載後直接執行、eval、關掉憑證驗證、chmod 777、rm -rf $變數/) | 沒有 | 沒有 | 沒有 | — |
| Jupyter notebook(.ipynb) | 有(程式格用語法樹檢查) | 沒有 | 沒有 | 沒有 | — |
| Vue、Svelte、HTML 與 Jinja 樣板 | 有(<script> 套用 JS/TS 規則,樣板找不跳脫的插入) | 沒有 | 沒有 | 沒有 | — |

Python 檢查得最深(語法樹的跨檔案資料流)。JavaScript、TypeScript、Java、Kotlin、C#、Go、PHP 的資料流也跨檔案(認得相對路徑的匯入、同一個 Go package、PHP 的 require、其他檔案的類別與注入的服務,最多經過三層檔案);Ruby、Rust、C、C++、Scala、Swift 是同一個檔案裡的資料流:追得到外部輸入經過變數、物件的欄位與類別的成員、傳給同一個檔案裡的函式之後流到危險的地方;其他語言的內建規則是逐行比對的寫法規則;要更深,安裝上表的工具或用 AI 審查。Semgrep 與 OSV-Scanner 對所有語言都有用。壓縮過的檔案與超過 2 MB 的檔案(notebook 是 20 MB)、虛擬環境與安裝好的第三方套件(site-packages、有 *.dist-info 的資料夾)會略過,並列在「檢查項目」頁最下面,外部工具在這些地方找到的也不算;R、Julia、Haskell 這類 Argus 不認得的程式檔完全不檢查,「檢查項目」頁的各語言板會列出這個專案裡有幾個。


## 桌面介面

以專案管理:每個程式碼資料夾是一個專案,檢測紀錄、標記和設定都記在專案底下。

- **側欄**:所有專案、專案清單(附最近一次的分數與判定)、設定。按 + 新增專案。
- **所有專案**:每個專案一列,顯示健康分數、判定、待處理的問題數、分數走勢、上次檢測時間;可以移除專案(只刪除這個工具裡的紀錄,不動專案資料夾)。
- **檢測台**(專案的第一個頁籤):選範圍(全專案、指定範圍、只檢查異動)與五種檢測方式之一,看範圍圖(檔案分層、模組、3D)、預估時間與費用、開始前的檢查,再開始檢測。指定範圍可以點選、框選檔案,或用「快選」一次選新加的、改過的、有問題的檔案。

進到一個專案後的頁籤:

| 頁籤 | 內容 |
|------|------|
| 總覽 | 健康分數、判定章、總評與建議的處理順序;各嚴重度數量、和上次比;立體網狀圖(可以切換成「依問題類型」「依嚴重度」看問題集中在哪);建議先處理、分數走勢、風險最高的檔案、拖了很久的問題、這次檢測的基本資料 |
| 問題 | 依嚴重度、狀態、來源、負責人、關鍵字篩選;程式片段含行號;複製位置、開啟檔案、標記誤報或接受風險、取消標記;複製「給 AI 代理的修改指令」;匯出 Excel、CSV、PDF、JSON、修改計畫(.md) |
| 檢查項目 | 每種語言檢查到什麼程度、全部 130 項檢查的總表、這次略過的檔案:每一項這次是正常、發現幾個、不適用(附原因)還是沒有執行(附原因與安裝方式);點有發現的那一列可以看它找到的問題 |
| 架構圖 | 2D 分層圖與 3D 網狀圖可以切換。2D 可以縮放(按鈕或 Ctrl + 滾輪)、依模組名稱搜尋並跳過去;循環依賴用紅色標出;點一個模組會亮出它依賴誰、改它會影響誰 |
| 資料流 | 每個函式的輸入、處理、輸出三欄圖;未驗證的外部輸入流到危險操作時用紅色標出。清單可以「依功能」分組(每個函式附一句依名稱推測的中文說明),也可以切回「依函式」 |
| 資料庫 | 資料表與外鍵的結構圖;點一張表看它的欄位,以及哪些函式讀寫它 |
| 測試 | 隨機抽幾個函式,用工具產生的模擬資料實際執行;有問題的函式多一組用來重現問題的資料。見下面「用模擬資料測試」 |
| 問答 | 針對這次檢測的結果向 AI 提問,回答附上程式位置 |
| 歷史 | 每次檢測的分數與問題數,可以回看任何一次;列出這次修好的問題 |
| 專案設定 | 顯示名稱、預設的檢測方式、不要檢測的資料夾、移除專案 |

檢測進行中的主畫面是立體網狀圖;上方是整體進度與八個階段的縮圖(滑鼠移過去顯示名稱與結果),右邊是逐行紀錄。檢測中可以切到設定或其他頁面,側欄上正在檢測的專案會顯示進度,點它就回到檢測畫面。

頁首專案名稱旁邊的「第 N 版」是目前看的檢測版次;按一下,所有版次從右邊滑進來,選一版就換成那一次的結果。

### 立體網狀圖

檢測中和查閱結果用的是同一張 3D 圖:一顆半透明、發光的球。

- **節點是檔案**。位置和顏色都代表「有多少檔案依賴它」:沒有人依賴的(入口、測試、腳本)在最外層球面,有人依賴的在裡面那層,4 個以上檔案依賴的核心在球心;顏色從靛藍(沒有人依賴)經過青色到近白(最多),左下角有對照條。節點越大行數越多。
- **光暈代表有問題**。光暈的顏色是這個檔案最嚴重的問題(灰白是低、黃是中、橘是高、紅是嚴重);沒有光暈就是沒有問題。
- **線**:穿過球內的是匯入關係;循環依賴是桃紅色,依賴到有高風險問題的檔案是橘色。只有真的檔案才有節點;同一層相鄰的節點有細線相連,用來看出層次,不代表匯入關係。
- **操作**:左鍵拖曳旋轉,中鍵拖曳平移,滾輪縮放,點節點選取。
- **檢測中**有兩個視角:左邊是全景,節點先排在外層(暗的),每檢查完一個階段亮一階;分析出依賴關係後,被依賴的檔案用動畫移到球心,連線一條一條長出來。右上是「正在處理」:鏡頭跟著正在檢查的檔案,只亮它和跟它有關的檔案,其餘變暗。
- **問題集中在哪**:右上角切到「依問題類型」或「依嚴重度」,節點會移動到各自的群,連線保持不斷。
- **找東西**:左上角可以搜尋,或只看有問題的、某個嚴重度的、核心檔案。符合的列成清單,每一列有「匯入幾個」「被幾個匯入」「幾個問題」,點一下就選到。選到的檔案右邊會先列出它的問題,點一個問題直接看,或按「看這個檔案的全部問題」。
- 檔案超過 320 個時只畫行數最多的 320 個,畫面上會寫明有幾個沒畫。
- **HTML 報告**裡有同一張圖的靜態版本(SVG,離線可開)。

需要 PySide6 完整版(含 Qt Quick 3D)。Windows 關閉動畫效果時,旋轉、流動的訊號與光暈的明暗都會停止。

流暢度:所有的線合成幾個幾何體一次畫出來;檢測在另一個行程執行,不會和畫面搶資源(同一個行程裡的 Python 執行緒會互相卡住)。

### 「已修好」怎麼認定

和上一次檢測比較時,上次有、這次沒有的問題,只有在下面的情況才算修好:

1. 檔案不見了,或那段程式已經不在檔案裡(程式真的改了);
2. 程式沒改,但同一個檢查工具這次有執行、結果是固定的(規則引擎),卻不再回報(例如修了別的檔案讓循環依賴消失);
3. 檔案改過、AI 這次重新審查過,而且不再提這個問題。

其他情況不算修好,原樣帶到這一次,狀態是「還沒處理」:程式沒改而問題是 AI 找到的(AI 每次的說法不一定相同,沒有重新講到不代表修好);或這次那項檢查沒有執行(例如改用快速檢測、工具沒安裝)。

另外,內容和上次完全相同的檔案不會再送 AI,直接沿用上次的 AI 結果。所以同一份程式檢測兩次,問題清單會一模一樣,不會出現「修好幾個、又多了幾個」。

### 用模擬資料測試

「測試」頁用來抽查:隨機抽 3、5 或 10 個函式(可以只抽有被檢測出問題的),用工具產生的模擬資料實際跑一次。

- **模擬資料依型別註記產生**:函式的參數有註記時(例如 `cfg: Config`、`path: Path`、`docs: list[Doc]`),執行時會自動建立對應的物件(dataclass 用它的預設值、Path 給一個真的範例檔案、日期給固定的日期);沒有註記的才依名稱猜。JSON 裡 `@` 開頭的是記號:`@auto` 自動建立物件、`@file` 與 `@dir` 範例檔案與資料夾、`@db` 測試資料庫連線。
- **模擬資料由工具產生**,每個函式三組:一般資料(依參數名稱與型別猜合理的值,例如 id 給 1、email 給信箱、金額給 100)、空值與零、極端值。資料以 JSON 顯示,可以直接改再執行,也可以還原。
- **有問題的函式多一組「問題資料」**:針對 SQL 注入、指令注入、路徑穿越、程式碼注入、不安全的反序列化、XSS、SSRF,放進對應的攻擊字串。如果那段字串原封不動進到 SQL、系統指令或檔案路徑,判定為「問題重現」,並標出是哪一個操作。
- 「問題」頁每個問題都有「用模擬資料測」,會把那個問題所在的函式帶到測試頁。
- **判定**:正常結束、丟出例外(附行號與訊息)、問題重現、沒有重現、被擋下(想動專案以外的檔案)、逾時(10 秒)、無法載入。每次執行會列出回傳值、印出的文字、函式向請求要了哪些參數,以及它做了哪些資料庫查詢、系統指令、檔案與網路操作。
- 可以把整批結果匯出成測試紀錄(.md)。
- **測試資料庫是真的**:檢測時已經從 `.sql` 檔與 ORM 模型推出專案有哪些資料表。測試時依這個結構建一個只存在記憶體裡的 SQLite,每張表放三筆有意義的資料(兩筆正常、一筆邊界:金額 0、狀態停用、文字空白),函式的查詢真的執行在上面。所以查得到與查不到、欄位或資料表不存在、金額加總錯誤都測得出來。每次執行都重建,不會連到專案真正的資料庫。頁面上可以展開看這些資料。專案沒有找到資料表結構時,才退回「每個查詢都回傳同一筆假資料」。
- **存成測試檔**:把執行過的模擬資料存成一個 pytest 檔案,之後每次改程式(或請 AI 改)都可以重跑。一般資料與邊界資料的測試鎖住當時的行為(回傳值、做了哪些查詢與指令),結果變了就失敗;問題資料的測試斷言「注入的字串不能進到危險操作」,問題還在時會失敗,修好之後才通過。這個工具不寫入專案,所以要先存在別的位置,再自己複製到專案的 tests 資料夾;執行時需要環境裡有安裝這個工具。

**怎麼做到不動專案**:每一批測試都先把專案複製到暫存資料夾,在另一個 Python 行程裡執行副本,跑完就刪掉。執行前把資料庫連線(sqlite3、psycopg2、pymysql 等)、系統指令、網路連線、eval 與 exec、反序列化換成「只記錄、不真的做」的模擬版本;檔案只能讀寫副本裡的,碰到副本以外的會被擋下。Flask 的 `request` 換成模擬的請求;沒有安裝的第三方套件用替身取代,所以不需要先裝好專案的相依套件。

限制:

- 只支援 Python 檔案最上層、名稱不是底線開頭的函式;類別的方法、其他語言還不能測。
- 測試資料庫是 SQLite,資料是依欄位名稱產生的三筆。專案用到 SQLite 沒有的語法(例如 PostgreSQL 專用的函式)時查詢會失敗;需要特定資料才會出現的問題,三筆資料不一定涵蓋得到。
- 這是為了不動到專案與外部系統而做的模擬,不是資安等級的沙箱:程式如果用這裡沒有換掉的方式(例如 ctypes 或直接呼叫作業系統的 API)去動外部,擋不住。不要拿它執行來路不明的程式。
- 模擬資料是依名稱猜的,不一定符合函式真正要的格式;格式不對時請直接改 JSON。

### 給 AI 代理的修改指令

這個工具不修改程式。每個問題都可以複製一份指令,直接貼給 Claude Code、Cursor 這類 AI 編程代理:

- 問題:位置、嚴重度、成因、風險、建議修法、目前的程式。
- 影響範圍:哪些模組直接匯入這個檔案、哪些間接受影響、這個函式的資料流、讀寫哪些資料表、同檔案的其他問題。
- 修改規則:只改必要的地方、不改對外行為、不能用關掉檢查的方式讓問題消失、不吞例外、判斷是誤報就不要改。
- 步驟:先讀懂、說出成因、先寫會失敗的測試、最小修改、查核、回報。
- 修改後的查核:既有測試、新增的測試、逐一檢查呼叫端、檢查 diff 只含必要修改、搜尋同樣的寫法,再加上依問題類型的驗證(資安用惡意輸入實測、效能要前後量測、資料庫要確認交易與遷移等),最後重新檢測確認問題消失且沒有新增問題。
- 回報格式。

「問題」頁的匯出選單可以把目前篩選到的所有問題匯出成一份修改計畫(.md):排好順序,一次處理一個。

AI 審查也會用到架構與資料流:標準與深度檢測送每個檔案給 AI 時,會附上它匯入誰、被誰匯入、是否在循環依賴裡、每個函式的輸入輸出(哪些是未驗證的外部輸入、哪些是危險操作)、讀寫哪些資料表;深度檢測再附上相關模組有哪些函式。

### 憑什麼相信結果(「可信度」頁)

這套工具的結果會被工程師挑戰,所以每一個結論都要查得到依據。「可信度」頁把這些放在一起:

- **每個問題有多大把握**:已確認(兩個以上獨立來源、結構上的事實、或用模擬資料重現過)、很可能(單一來源,但看的是語法結構或資料流)、需要人看(逐行比對的寫法規則、AI 信心不足)。分級看證據的種類,不看 AI 自己報的信心;問題明細會寫「憑什麼這樣判斷」。
- **這套工具自己準不準**:內建 61 題已知答案的題庫(有問題的程式,和同一件事的安全寫法)。2026-11-23 量到召回率 95%、精確率 98%;抓不到的題目留在題庫裡並寫明原因。這是在小例子上的表現,真實專案會比較低。
- **檢測前的自我檢查**:每次檢測先拿內建樣本測各個檢查引擎;有引擎沒有正常運作時,品質門檻不會顯示通過。
- **程式碼送去了哪裡**:送到哪個服務、幾個檔案、遮掉了什麼、哪些依設定沒有送。「設定」可以改成只用這台電腦上的模型;「專案設定」可以指定不送給 AI 的路徑。
- **哪些有檢查、哪些沒有**:對照 OWASP Top 10,每一類寫明沒有涵蓋什麼(權限控管與設計層面的問題沒有規則可以判斷)。
- **不準的規則**:統計每條規則被標成誤報的比例。工具不會自己關掉規則;停用要寫理由,之後每次檢測都會顯示它略過了幾個問題。
- **檢測環境**:程式版本、工具版本、規則識別碼、AI 模型、當時的門檻規則;和上次不同的地方會列出來。
- **稽核紀錄**:檢測、標記、停用規則、改門檻、改設定、匯出、送出程式碼給 AI,每一筆都帶著前一筆的雜湊,改過或刪過驗得出來,可以匯出。

品質門檻的規則可以在「專案設定」調整(失敗條件、最低分數、哪些可信度計入)。做不到的部分寫在下面的「還沒做的部分」。

### 改了程式之後看得出來嗎

- **這次的變化**(總覽):和上一版比哪些檔案改過、新增或刪除,因此新出現哪些問題,分數從幾分變幾分。沒有檔案改過時會直接說。改過但這次沒有經過 AI 的檔案、上次有這次沒有執行的檢查,也會寫出來。
- **第幾版出現**:每個問題記得自己是第幾版出現的。重新檢測之後「新增」會變成「還沒處理」,但問題頁的「最近三版出現」仍然找得到它。
- **健康分數不會卡在 0**:分數 = 100 × 12.5 ÷ (12.5 + 每千行的加權問題數) × (1 − 架構折扣)。問題再多,多一個嚴重問題分數還是會往下。
- **一執行就當掉的錯誤是嚴重**:語法錯誤、用到沒有定義的名稱,預設的品質門檻會擋。
- **匯入了改過的檔案的檔案,AI 也會重新看**,並附上改過的檔案現在的內容。
- **植入測試**(可信度頁,或 `codereview seedtest`):把專案複製一份,在副本裡放進已知的 bug,再檢測一次,看抓到幾個。在作者自己的專案上:當掉類 4 個抓到 4 個、資安類 5 個抓到 5 個、邏輯錯誤 8 個抓到 1 個。
- **邏輯錯誤要靠測試**:條件寫反、少算一筆,規則看不出來。「專案設定」可以打開「檢測時在副本上執行專案自己的測試」,失敗的測試會列成問題;預設關閉,因為這會執行專案的程式。專案沒有 CI 設定時也會提醒。

- **行為基準**(預設開啟):替每個函式(包含類別的方法)準備三組固定的模擬資料,在專案的副本、隔離的環境裡執行,把結果記成基準。之後改過的檔案會重新執行,結果和基準不同就報「行為改變」:這是沒有測試時抓邏輯錯誤的辦法。故意的修改標記為接受風險後,就換成新的基準。
- **改過的行有沒有被執行到**:「這次的變化」會寫這次改了幾行、行為比對實際執行到其中幾行、哪幾行沒有被執行到。沒有被執行到的行,邏輯錯誤仍然可能藏在裡面,工具不會假裝檢查過。
- **資料流追得到繞一層的寫法**:外部輸入經過另一個函式、另一個檔案、物件的屬性、建構子的參數、模組層的變數才到危險操作,都追得到。執行時才決定呼叫誰的(用字典或 getattr 分派)、經過佇列的,追不到,題庫裡留著這幾題。
- **歷史頁**:每一版標出新出現幾個、修好幾個;右邊列出那一版新出現的問題,點了看明細。舊的檢測紀錄會自動用現在的算法重算分數,走勢才比得起來。
- **不在檢測範圍的檔案改了會講**:被設定排除的資料夾、太大或產生的檔案,內容不檢查,但改了會列出來,品質門檻會警告。
- **執行專案的測試有防護**:測試行程不能連到這台電腦以外的地方,也不能寫到副本以外的位置;可以指定測試指令(例如 `npm test`)與執行測試用的 Python。


第三組十位挑戰者問的是「沒報出來的地方能不能放心」。三輪之後多了三樣東西:一般程式錯誤的檢查(索引多一格、互相矛盾的條件、沒檢查就除以長度、開檔沒關、沒有時區的時間、async 的陷阱),題庫也加入這一類;每次實測後算出哪些函式從來沒有被執行過;以及「最可能還藏著問題的地方」排名,每個檔案都寫出理由。這套工具不能保證找出所有錯誤。

針對大型商用軟體又做了五輪:用 48 萬行的專案實測並修掉被上限截掉的資料;資料流頁新增整個專案的流向圖(來源、處理的檔案、資料表、出口),2D 與 3D 各一張;改過的檔案會和上次檢測時的內容比對,列出邏輯被改到的行,並把前後差異交給 AI;植入測試看得到進度,結果分成「程式抓到」與「AI 抓到」;可以匯出 SARIF(`--sarif`)。圖示與啟動畫面的圖由 `tools/make_brand.py` 產生。

第四批檢查是查了 CWE Top 25(2025)、OWASP Top 10:2025 與 GitHub 上的開源工具之後加的:缺少身分檢查的路由、檔案上傳、出錯時放行、錯誤訊息洩漏、會卡死的正規表示式、先檢查再更新、套件宣告和實際匯入對不上、沒人用的程式、執行不到的程式、認知複雜度、沒有檢查的測試。可信度頁多了 CWE Top 25 對照表與專案的體質數字,並可以匯出 SBOM(`--sbom`,CycloneDX 1.6)。

第五批:可以在程式裡用註解略過某一行的問題(`# argus: ignore[規則代號] 理由`,沒寫理由不生效,略過的都會列出來);專案可以在設定裡定義自己的規則;新增開放式轉址、大量指派、越權取資料、分層、傳染性授權、開發用套件的檢查;架構圖頁多了依賴矩陣與呼叫鏈,樹狀地圖可以改成依實測比例上色。

### 設計與動畫

黑色風格:純黑底、深灰的面板,主色是訊號青,只有異常才用紅字,判定用一枚印章,一頁只有一個大數字。顏色、字型、間距與動畫規則都集中在 `ui/CodeReview/Constants.qml`。

動畫的規則:每個動作都有原因;只用兩條曲線(移動與出現);操作回饋約 150ms;換頁時外框不動、只有內容淡入並上移;數字用滾動的;選取的底色在項目之間滑動;檢測完成時各區塊依閱讀順序錯開進場,然後整頁停住不再動。立體網狀圖是例外:它會持續脈動(訊號沿連線流動、有問題的節點緩慢明暗、檢測中整張圖慢慢轉),因為那些動作本身在表示狀態。Windows 關閉動畫效果時,這些全部不播放。

## 設定 AI

- Claude(預設):到「設定」頁貼上 API 金鑰,按「儲存金鑰」。金鑰在 Windows 會用 Windows 的資料保護功能加密後存在這台電腦,只有你的 Windows 帳號解得開;macOS 存在「鑰匙圈」,Linux 存在系統鑰匙圈(GNOME Keyring 或 KWallet)。也可以改用環境變數 `ANTHROPIC_API_KEY`,有設定時以環境變數為準。預設模型是 `claude-opus-5-5`,可以在「設定」改成 Sonnet 或 Haiku。模型拒答時會自動改用伺服器指定的備用模型。
- Ollama(本機,程式碼不外傳):安裝 Ollama 並下載模型,例如 `ollama pull qwen2.5-coder:14b`,在「設定」選 Ollama。
- 其他 AI 服務:在「設定 → AI 審查」選「其他 AI 服務」,有 OpenAI、Gemini、Azure OpenAI、Mistral、DeepSeek、Groq、xAI、OpenRouter、Together、Qwen、Kimi、GLM、LM Studio;沒有列出的可以自己新增(要支援 OpenAI 相容的 /chat/completions)。
- 介面語言:繁中、简中、English、日本語、한국어、Español、Français、Deutsch、Português;預設跟著系統的顯示語言,認不得的用英文。
- 送給 AI 前會先遮罩密碼與金鑰。
- 你標記為誤報的問題和理由,下次檢測會告訴 AI,類似的情況不再回報。

## 命令列

```powershell
python -m codereview.cli scan C:\Projects\MyApp --mode standard
python -m codereview.cli scan C:\Projects\MyApp --mode quick --gate --json C:\Reports\result.json --xlsx C:\Reports\issues.xlsx --pdf C:\Reports\summary.pdf
python -m codereview.cli ask C:\Projects\MyApp "哪些地方有 SQL 注入的風險?"
python -m codereview.cli benchmark
python -m codereview.cli seedtest C:\Projects\MyApp --require 0.8
python -m codereview.cli seedtest C:\Projects\MyApp --mode standard --seed 7
python -m codereview.cli scan C:\Projects\MyApp --mode quick --behaviour --gate
python -m codereview.cli scan C:\Projects\MyApp --mode quick --run-tests --gate
python -m codereview.cli audit --export C:\Reports\audit.csv
```

- `benchmark`:用內建題庫量這套工具的精確率與召回率,列出漏掉與誤報的題目。
- `seedtest`:在專案的副本裡植入已知的 bug,看檢測抓到幾個;`--require 0.8` 表示當掉類與資安類抓到的比例低於八成時結束碼是 2。
- `--behaviour`:建立並比對行為基準(桌面版預設開啟,命令列要自己加)。
- `seedtest --mode standard`:連 AI 一起測,AI 只審查被植入的檔案,會用到 AI 費用;`--seed` 換一組隨機位置。
- `--run-tests`:把專案複製一份,在副本上執行它自己的測試(pytest),失敗的測試列成問題。
- `audit`:驗證稽核紀錄有沒有被改過(被改過時結束碼是 1),加 `--export` 匯出成 CSV。

- `--gate`:品質門檻失敗(這次新增了嚴重問題)時,結束碼是 2,可以用來擋下合併。
- `--cost-cap 5`:AI 費用到 5 美元就停止送 AI,檢測照常完成。
- 輸出檔不能放在被檢測的專案裡面。

## 接到 CI

`docs/ci/` 有 GitHub Actions 和 GitLab CI 的範本:每個合併請求跑一次快速檢測,門檻失敗就擋下,並把 HTML 報告和 JSON 結果存成附件。

## 資料存放位置與團隊共用

- 預設存在 Windows 的 `%LOCALAPPDATA%\CodeReviewApp\`、macOS 的 `~/Library/Application Support/CodeReviewApp/`、Linux 的 `~/.local/share/CodeReviewApp/`(SQLite 資料庫、設定、報告),不會寫進被檢測的專案。用環境變數 `CODEREVIEW_HOME` 可以換位置。
- 要讓整個團隊共用同一份檢測紀錄,把環境變數 `CODEREVIEW_DB_URL` 設成共用資料庫的連線字串,例如 `postgresql+psycopg://user:password@server/codereview`(需要另外安裝 `psycopg`)。命令列也可以用 `--db-url`。
- 沒有網路的環境,設定 `CODEREVIEW_OFFLINE=1` 會跳過需要連網的 Semgrep 規則下載和 pip-audit。

## 還沒做的部分

規劃裡有、但這一版沒有做的項目:

- **功能地圖的操作畫面**:只支援 QML(Qt Quick)介面;Qt Widgets 的 .ui、WinForms、WPF、網頁介面沒有畫面,只有「從程式查」的關係圖。
- **獨立的準確度評測**:題庫是自己出的(121 題),只量不用 AI 的快速檢測;還沒有接公開的評測集,AI 審查的準確度也還沒有量。
- **稽核紀錄的保護**:防得了改一筆或刪一筆,防不了有資料庫權限的人整條重算;「誰」記的是電腦的使用者名稱,沒有登入驗證。
- **帳號與權限**:目前沒有登入,也沒有「只有本人和主管看得到個人統計」的權限控管。共用資料庫時,能連上資料庫的人都看得到全部紀錄。
- **多人同時使用的網頁伺服器**:現在是每個人自己電腦上的桌面程式,可以共用資料庫,但沒有集中的網頁版。
- **測試頁支援的範圍**:只能測 Python 最上層的函式;類別方法、需要真實資料庫內容才測得出來的問題、其他語言都還不行。
- **各語言的分析深度**:JavaScript、TypeScript、Java、C#、Go、C、C++、PHP、Ruby 有內建寫法規則、架構圖、AI 審查和可加裝的工具,跨檔案的資料流(污點)分析支援 Python、JavaScript/TypeScript、Java、Kotlin、C#、Go 與 PHP,其他語言只做檔案內的;資料庫結構讀得懂 .sql 檔與 Python 的 ORM。C#、Java、PHP 沒有專用的外部工具(知識庫的「語言總覽」有每種語言的深度)。
- **污點追蹤的限制**:跨函式、跨檔案(匯入的模組)追得到;淨化函式還不分出口種類(例如 HTML 跳脫之後組 SQL 會漏報)。
- **連線實際資料庫比對結構**:資料庫結構完全從程式碼推出,不會連線。
- **英文與其他語言的介面**:介面、檢測步驟與常見規則的標題都有翻譯;少見規則的說明、部分檢測紀錄、交給 AI 代理的修改包、使用說明仍是繁體中文。
- **macOS 與 Linux 版**:這一版才開始提供,在 GitHub 的主機上通過測試與冒煙測試,但還很少在實際的電腦上用過;macOS 版沒有經過 Apple 公證。不支援 32 位元(Qt 6 沒有 32 位元版)。

## 開發

| 位置 | 內容 |
|------|------|
| `src/codereview/` | 檢測核心:`scan.py` 是唯一把各模組串起來的地方 |
| `src/codereview/desktop/` | 桌面介面的 Python 端(PySide6),把 QML 和檢測核心接起來 |
| `ui/` | Qt Design Studio 專案,開啟 `ui/CodeReview.qmlproject` |
| `ui/mock/` | 只給 Qt Design Studio 預覽用的假資料,實際執行時不會載入 |
| `tests/` | 測試;`tests/fixtures/demo_shop` 是一個埋了各種問題的示範專案 |
| `docs/` | 使用說明、授權文件、CI 範本、畫面截圖、參考資料 |

修改介面:

1. 用 Qt Design Studio 開啟 `ui/CodeReview.qmlproject`。骨架是 `CodeReviewContent/Screen01.ui.qml`,每個頁面是一個 `XxxPage.qml`。
2. 預覽時使用 `ui/mock/CodeReviewBackend/Backend.qml` 的假資料;改其中的 `state` 和 `page` 可以看不同畫面。
3. 顏色、字型、間距、動畫規則集中在 `ui/CodeReview/Constants.qml`。
4. 新增 Backend 屬性或函式時,`src/codereview/desktop/backend.py` 和 mock 的 `Backend.qml` 要一起加,名稱要相同。

執行測試:

```powershell
python -m pytest -v
```

測試全部使用假的 AI 或快速檢測,不需要 API 金鑰,也不會連網。`tests/test_desktop.py` 會在背景載入整個 QML 介面的每一頁,確認沒有任何 QML 錯誤或警告。

## 授權

MIT 授權,見 [LICENSE](LICENSE)。第三方元件依各自的授權條款使用,清單在 `docs/legal/THIRD_PARTY_NOTICES.md` 與程式裡的「設定 → 關於與維護」。

---

意見回饋:mattchung1110@gmail.com(程式裡「設定 → 關於與維護 → 寫信回饋」)· 作者:Chung Chi Cheng
