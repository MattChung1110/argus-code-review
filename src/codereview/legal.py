"""授權條款、第三方授權聲明、隱私說明(設定 → 關於;docs/legal 有同樣內容的文件)。

第三方元件的清單在執行時從已安裝的套件資訊讀出來(Argus 依賴的套件,連同它們依賴的套件),所以版本永遠和實際使用的一致。
著作權人:CHUNG CHI CHENG。本軟體以 MIT 授權釋出(專案根目錄的 LICENSE)。"""
from __future__ import annotations

import re
from importlib import metadata

OWNER = "CHUNG CHI CHENG"

MIT_TEXT = """MIT License

Copyright (c) 2026 CHUNG CHI CHENG

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

LICENSE_TEXT = f"""Argus(CodeReviewApp)以 MIT 授權釋出

著作權所有 © 2026 {OWNER}。

簡單地說:任何人都可以免費使用、複製、修改、合併、發布、散布、再授權或販售本軟體,
唯一的條件是在所有複本或重要部分裡保留著作權聲明與這份授權聲明。本軟體依「現狀」提供,不附任何保證;
檢測結果是協助判斷的參考,不保證找出所有問題,也不保證每個問題都成立,AI 審查的結果也可能有誤。
本軟體包含的第三方元件依各自的授權條款使用(見「第三方授權聲明」)。

以下英文原文為正式授權條款:

""" + MIT_TEXT

PRIVACY_TEXT = """Argus 隱私說明

存在哪裡
- 檢測紀錄、問題、標記、修改紀錄、設定、異常紀錄都存在這台電腦的使用者資料夾(Windows:%LOCALAPPDATA%\\CodeReviewApp;macOS:~/Library/Application Support/CodeReviewApp;Linux:~/.local/share/CodeReviewApp)。AI 金鑰在 Windows 加密存在同一個資料夾,在 macOS、Linux 存在系統鑰匙圈。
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
"""

# 常見的授權名稱整理成好讀的寫法
_LICENSE_NAMES = [
    # LGPL 2.x 的各種寫法(LGPL v2.1、LGPL 2.1、GNU LGPL version 2.1、Library GPL);寫明 3 的才是 3.0,
    # 版本看不出來的不猜,標成 LGPL
    (r"(?i)LGPL[\s-]*v?(?:ersion\s*)?2|Lesser General Public License,?\s*v?(?:ersion\s*)?2|Library General Public License",
     "LGPL-2.1"),
    (r"(?i)LGPL[\s-]*v?(?:ersion\s*)?3|Lesser General Public License,?\s*v?(?:ersion\s*)?3|LGPLv3", "LGPL-3.0"),
    (r"LGPL|Lesser General Public License", "LGPL"), (r"GPL", "GPL"), (r"Apache", "Apache-2.0"), (r"\bMIT\b", "MIT"),
    (r"BSD", "BSD"), (r"PSF|Python Software Foundation", "PSF"), (r"MPL|Mozilla", "MPL-2.0"), (r"ISC", "ISC"),
]


def _license_of(dist: metadata.Distribution) -> str:
    meta = dist.metadata
    text = " ".join(filter(None, [meta.get("License-Expression") or "", meta.get("License") or ""]
                         + [c for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]))
    for pattern, name in _LICENSE_NAMES:
        if re.search(pattern, text):
            # 「Qt for Python」只寫在 PySide6 與 shiboken6 上;別的 LGPL 套件照它自己的版本寫
            qt = name == "LGPL-3.0" and (meta.get("Name") or "").lower().startswith(("pyside6", "shiboken6"))
            return "LGPL-3.0(Qt for Python)" if qt else name
    first = (meta.get("License") or "").strip().splitlines()
    return first[0][:40] if first else "見套件內的授權檔"


def third_party(root: str = "codereview") -> list[dict]:
    """Argus 依賴的套件(連同它們依賴的),每一個 {name, version, license, homepage}。"""
    seen: dict[str, dict] = {}
    queue = [root]
    while queue:
        name = queue.pop()
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        key = dist.metadata["Name"].lower()
        if key in seen:
            continue
        if key != root:
            urls = dist.metadata.get_all("Project-URL") or []
            home = dist.metadata.get("Home-page") or (urls[0].split(",", 1)[-1].strip() if urls else "")
            seen[key] = {"name": dist.metadata["Name"], "version": dist.version, "license": _license_of(dist), "homepage": home}
        else:
            seen[key] = {}
        for requirement in dist.requires or []:
            if "extra ==" in requirement:
                continue
            queue.append(re.split(r"[\s;<>=!~\[(]", requirement, maxsplit=1)[0])
    rows = [row for row in seen.values() if row]
    return sorted(rows, key=lambda r: r["name"].lower())


LGPL_NOTE = ("PySide6 與 Qt 以 LGPL-3.0 授權使用:Argus 以動態連結的方式使用它們,你可以換成自己編譯的相容版本。"
             "Qt for Python 的原始碼可以從 https://download.qt.io/official_releases/QtForPython/ 取得;"
             "LGPL-3.0 全文見 https://www.gnu.org/licenses/lgpl-3.0.html 。")


OWNER_EN = OWNER

LICENSE_TEXT_EN = MIT_TEXT + """
Third-party components included in Argus are used under their own licences (see "Third-party notices").
"""

PRIVACY_TEXT_EN = """Argus Privacy Notice

Where data is stored
- Scan history, issues, marks, fix history, settings and incident records are stored in this computer's user folder (Windows: %LOCALAPPDATA%\\CodeReviewApp; macOS: ~/Library/Application Support/CodeReviewApp; Linux: ~/.local/share/CodeReviewApp). AI keys are stored encrypted in the same folder on Windows, and in the system keyring on macOS and Linux.
  When a shared database is configured (CODEREVIEW_DB_URL), records are stored in that database.
- AI keys (one per service) are encrypted with Windows DPAPI; only the same Windows account can decrypt them.

What is sent
- Code is sent only when you choose Standard or above, or use Ask or the executive summary, and only to the AI service you chose in Settings
  (Claude sends it to Anthropic; other services such as OpenAI or Gemini send it to that service's URL).
  Recognisable keys, passwords and personal data are masked before sending; which files, how many bytes and how many items were masked are recorded in the audit log and on the Costs page.
- With "Only models on this computer", or with Ollama, LM Studio and other services on this computer, code never leaves this computer.
- Update check: at most once a day after starting, Argus reads the latest release information from GitHub (api.github.com); "Check for updates now" does the same. It sends no project content or personal data (GitHub sees this computer's IP address, as with any web page). You can turn the automatic check off in Settings → About and maintenance, and offline mode (CODEREVIEW_OFFLINE) never checks. Argus never downloads or installs anything by itself.
- Argus collects no usage statistics and has no automatic reporting. Incident records stay on this computer; to share them, you decide with "Export diagnostics".

Scanned projects
- Read only, never modified; hashes are checked before and after each scan.
- Runtime and above, the Tests page and the Feature map interface run the project's code (in a copy, in a separate process); you are asked whether you trust the project before the first time.
"""

LGPL_NOTE_EN = ("PySide6 and Qt are used under LGPL-3.0: Argus links to them dynamically, and you may replace them with a compatible build of your own. "
                "Qt for Python source code is available at https://download.qt.io/official_releases/QtForPython/ ; "
                "the full LGPL-3.0 text is at https://www.gnu.org/licenses/lgpl-3.0.html .")


def texts(language: str) -> dict:
    """授權、隱私、LGPL 聲明的文字。英文介面給英文;简体中文給繁體原文轉簡體;其他給繁體原文。"""
    if language == "en":
        return {"license": LICENSE_TEXT_EN, "privacy": PRIVACY_TEXT_EN, "lgpl": LGPL_NOTE_EN}
    base = {"license": LICENSE_TEXT, "privacy": PRIVACY_TEXT, "lgpl": LGPL_NOTE}
    if language == "zh_CN":
        try:
            import opencc

            convert = opencc.OpenCC("tw2sp").convert
            return {k: convert(v) for k, v in base.items()}
        except Exception:  # noqa: BLE001 - 沒有 OpenCC 就用繁體原文
            return base
    return base


# 只在 macOS、Linux 安裝的套件(金鑰存在系統鑰匙圈),與一起打包的圖示字型(macOS、Linux 用):
# 在 Windows 上產生清單時算不到,固定列出
PLATFORM_ONLY = [
    {"name": "Python runtime (CPython, in the packaged downloads)", "version": "3.12", "license": "PSF-2.0",
     "homepage": "https://www.python.org/"},
    {"name": "PyInstaller bootloader (in the packaged downloads)", "version": "6.16.0",
     "license": "GPL-2.0-or-later with the PyInstaller bootloader exception", "homepage": "https://pyinstaller.org/"},
    {"name": "Phosphor Icons (icon font, macOS and Linux)", "version": "1.3.0", "license": "MIT",
     "homepage": "https://github.com/phosphor-icons/homepage"},
    {"name": "keyring", "version": "25.7.0", "license": "MIT", "homepage": "https://github.com/jaraco/keyring"},
    {"name": "jaraco-classes", "version": "3.4.0", "license": "MIT", "homepage": "https://github.com/jaraco/jaraco.classes"},
    {"name": "jaraco-context", "version": "6.1.2", "license": "MIT", "homepage": "https://github.com/jaraco/jaraco.context"},
    {"name": "jaraco-functools", "version": "4.6.0", "license": "MIT", "homepage": "https://github.com/jaraco/jaraco.functools"},
    {"name": "more-itertools", "version": "11.2.1", "license": "MIT", "homepage": "https://github.com/more-itertools/more-itertools"},
    {"name": "SecretStorage", "version": "3.5.0", "license": "BSD-3-Clause", "homepage": "https://github.com/mitya57/secretstorage"},
    {"name": "jeepney", "version": "0.9.0", "license": "MIT", "homepage": "https://gitlab.com/takluyver/jeepney"},
    {"name": "cryptography", "version": "51.0.0", "license": "Apache-2.0 OR BSD-3-Clause", "homepage": "https://github.com/pyca/cryptography"},
    {"name": "cffi", "version": "2.1.1", "license": "MIT", "homepage": "https://cffi.readthedocs.io"},
    {"name": "pycparser", "version": "3.12", "license": "BSD-3-Clause", "homepage": "https://github.com/eliben/pycparser"},
]


def _with_platform_only(rows: list[dict]) -> list[dict]:
    names = {r["name"].lower().replace("_", "-").replace(".", "-") for r in rows}
    extra = [r for r in PLATFORM_ONLY if r["name"].lower().replace("_", "-").replace(".", "-") not in names]
    return sorted(rows + extra, key=lambda r: r["name"].lower())


def notices_markdown() -> str:
    """第三方授權聲明(給 docs/legal 與安裝包用)。"""
    lines = ["# 第三方授權聲明", "", "Argus 使用下列開放原始碼元件,依各自的授權條款使用。", "", LGPL_NOTE, "",
             "| 元件 | 版本 | 授權 | 網址 |", "|---|---|---|---|"]
    lines += [f"| {r['name']} | {r['version']} | {r['license']} | {r['homepage']} |" for r in _with_platform_only(third_party())]
    return "\n".join(lines) + "\n"


def notices_markdown_en() -> str:
    """Third-party notices in English (THIRD_PARTY_NOTICES.md at the project root, for GitHub)."""
    lines = ["# Third-party notices", "",
             "Argus uses the open-source components below, each under its own license. "
             "The list covers the runtime dependencies in `requirements.txt` and the packages they depend on.", "",
             LGPL_NOTE_EN, "",
             "Optional external tools (Semgrep, ESLint, gitleaks, OSV-Scanner and others) are not bundled; "
             "Argus only runs them when you have installed them yourself.", "",
             "| Component | Version | License | Homepage |", "|---|---|---|---|"]
    for r in _with_platform_only(third_party()):
        license_name = r["license"].replace("(Qt for Python)", " (Qt for Python)")
        if license_name == "見套件內的授權檔":
            license_name = "see the license file in the package"
        lines.append(f"| {r['name']} | {r['version']} | {license_name} | {r['homepage']} |")
    return "\n".join(lines) + "\n"
