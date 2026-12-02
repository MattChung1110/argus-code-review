## Argus 0.2.0: first public release

Argus is a read-only code review desk for Windows, macOS and Linux. It maps your project in 2D and 3D: architecture, the data flow of every function and the database schema. It finds bugs and security risks with built-in rules, optional external tools and optional AI review. It never changes your files.

### Download

Pick the file for your computer:

| Your computer | File |
| --- | --- |
| Windows 10 (1809+) / 11, Intel or AMD | `Argus-0.2.0-windows-x64-Setup.exe` (installer) or `Argus-0.2.0-windows-x64-portable.zip` |
| Windows 11 on ARM (Snapdragon, Surface Pro X / 11) | `Argus-0.2.0-windows-arm64-Setup.exe` or `…-windows-arm64-portable.zip` |
| Mac with Apple silicon (M1 and later) | `Argus-0.2.0-macos-arm64.dmg` |
| Mac with an Intel processor | `Argus-0.2.0-macos-x64.dmg` |
| Linux x64 (Ubuntu 22.04+, Debian 12+, Fedora 36+) | `Argus-0.2.0-linux-x64.AppImage`, `.deb` or `.tar.gz` |
| Linux ARM64 (Ubuntu 24.04+, Raspberry Pi 5 with a 64-bit OS) | `Argus-0.2.0-linux-arm64.AppImage`, `.deb` or `.tar.gz` |

Not sure which one? Windows: Settings → System → About → *System type*. Mac: Apple menu → About This Mac (*Apple M…* or *Intel*). Linux: `uname -m` (`x86_64` or `aarch64`). There are no 32-bit builds: Qt 6 has none.

**Windows SmartScreen warning.** The files are not code-signed yet, so Windows may show "Windows protected your PC" (unknown publisher). Click **More info**, then **Run anyway**. The Windows installer puts Argus in your user folder with Start menu and desktop shortcuts; no administrator rights are needed.

**macOS: first launch.** The app is not signed with an Apple Developer ID or notarized. Open the .dmg and drag Argus to Applications. Open Argus once; macOS blocks it. Then open **System Settings → Privacy & Security**, click **Open Anyway** next to Argus, and open it again. On macOS 14 and older, Control-click Argus and choose **Open** also works. Needs macOS 13 or later.

**Linux.** Make the AppImage executable (`chmod +x Argus-*.AppImage`) and run it. If it does not start, install FUSE (`libfuse2t64` on Ubuntu 24.04, `libfuse2` on 22.04) or run it with `--appimage-extract-and-run`. The `.deb` installs to `/opt/argus` (`sudo apt install ./Argus-….deb`); the `.tar.gz` has an `install.sh` that installs for your user only. CJK text needs a CJK font such as `fonts-noto-cjk`.

The macOS and Linux builds are new in this release. They pass the tests and the smoke test on GitHub's machines, but have had little use on real computers; please report problems. Every file is built by the `Release` workflow on GitHub's own machines for that system, straight from the tagged commit.

### First steps

1. Open Argus and click **Tutorial** at the bottom of the sidebar.
2. Press **Open the sample project**. The tutorial then walks through the whole workflow on a small project with planted problems:
   - scan;
   - read the results;
   - export a fix pack for an AI coding agent;
   - import its report;
   - scan again to confirm the fixes.
3. To scan your own code, click **Add project** and choose a folder.

AI review is optional. Quick scans need no account and no network. To use AI, open **Settings → AI review**:
- Claude, OpenAI, Google Gemini and DeepSeek are pre-filled; paste a key.
- Or use Ollama / LM Studio on your own computer.

### Highlights

- Five scan modes, from rules-only to deep AI review with an adversarial second pass.
- 176 checks across Python, JavaScript/TypeScript, Java, Kotlin, C#, Go, PHP, Ruby, C/C++, Rust, Swift and more. The Checks page shows what ran and what did not, and why.
- Views:
  - 3D code network;
  - architecture in six views (2D layers, risk matrix, treemap, dependency matrix, call chain, 3D);
  - 2D and 3D data-flow maps;
  - 2D and 3D database schema.
- A fix loop for AI coding agents: worksheets and report templates, verification of every claim, and a confirming rescan.
- Nine interface languages; the default follows your system language.
- MIT licensed.

Feedback: mattchung1110@gmail.com, or open an issue.

---

### 中文說明

Argus 是「只檢測、不修改」的程式碼審查工具,支援 Windows、macOS 與 Linux。它會:
- 把專案畫成 2D 與 3D 的架構圖、資料流與資料庫結構;
- 用內建規則、外部工具與(選用的)AI 找出問題。

**下載**:照你的電腦選檔案。
- Windows(Intel、AMD):`Argus-0.2.0-windows-x64-Setup.exe` 是安裝程式(裝到使用者資料夾,建立開始功能表與桌面捷徑,不需要系統管理員權限);`…-windows-x64-portable.zip` 是免安裝版。
- ARM 的 Windows 11(Snapdragon、Surface):`…-windows-arm64-Setup.exe` 或 `…-windows-arm64-portable.zip`。
- Apple 晶片的 Mac:`Argus-0.2.0-macos-arm64.dmg`;Intel 的 Mac:`…-macos-x64.dmg`。需要 macOS 13 以上。
- Linux x64:`Argus-0.2.0-linux-x64.AppImage`(也有 `.deb`、`.tar.gz`);ARM64:`…-linux-arm64` 的檔案。
- 不知道是哪一種:Windows 看「設定 → 系統 → 關於 → 系統類型」;Mac 看「關於這台 Mac」(Apple M… 或 Intel);Linux 執行 `uname -m`(x86_64 或 aarch64)。不支援 32 位元(Qt 6 沒有 32 位元版)。

**Windows 跳出「Windows 已保護您的電腦」**:這一版還沒有程式碼簽章,所以會顯示「未知的發行者」。按「其他資訊」,再按「仍要執行」即可。

**macOS 第一次打開**:沒有 Apple 開發者簽章與公證。把 Argus 拖到「應用程式」後先打開一次(會被擋下),再到「系統設定 → 隱私權與安全性」,在 Argus 旁邊按「仍要打開」,然後再打開一次。macOS 14 以前也可以按右鍵選「打開」。

**Linux**:AppImage 要先 `chmod +x` 才能執行;打不開時安裝 FUSE(Ubuntu 24.04 是 `libfuse2t64`,22.04 是 `libfuse2`),或加上 `--appimage-extract-and-run`。中文需要 CJK 字型(例如 `fonts-noto-cjk`)。

macOS 與 Linux 版是這一版才開始提供的,在 GitHub 的主機上通過測試與冒煙測試,但還很少在實際的電腦上用過,有問題請回報。所有檔案都是 GitHub 用各系統的主機,從這個標籤的原始碼直接打包的。

**第一次使用**:
1. 點側邊欄下方的「教學」,按「打開樣本專案」。
2. 照著做一次:檢測 → 看結果 → 匯出修改包交給 AI 代理 → 匯入回報 → 再檢測確認。
