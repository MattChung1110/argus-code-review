"""README 與發行說明裡的「我該下載哪個」表格:每個檔名都是可以直接點的下載連結,版本號跟著 codereview.__version__。

表格放在 <!-- downloads:start --> 與 <!-- downloads:end --> 之間;發版時(docs/RELEASING.md)跑一次:
  python tools/download_table.py           更新 README.md、README.zh-TW.md、docs/releases/v<版本>.md 與 latest.md
  python tools/download_table.py --check   只檢查是不是最新的(測試用)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from codereview import PROJECT_URL, __version__  # noqa: E402

START, END = "<!-- downloads:start -->", "<!-- downloads:end -->"

# (平台標籤, 英文的電腦說明, 中文的電腦說明, [(檔名結尾, 英文說明, 中文說明)])
ROWS = [
    ("windows-x64", "Windows 10 (1809 or later) or 11, Intel or AMD", "Windows 10(1809 以上)或 11,Intel 或 AMD",
     [("-Setup.exe", "installer", "安裝程式"), ("-portable.zip", "portable", "免安裝版")]),
    ("windows-arm64", "Windows 11 on ARM (Snapdragon, Surface Pro X, Surface Pro 11)",
     "ARM 的 Windows 11(Snapdragon、Surface Pro X、Surface Pro 11)",
     [("-Setup.exe", "installer", "安裝程式"), ("-portable.zip", "portable", "免安裝版")]),
    ("macos-arm64", "Mac with Apple silicon (M1 and later)", "Apple 晶片的 Mac(M1 以後)", [(".dmg", "disk image", "磁碟映像檔")]),
    ("macos-x64", "Mac with an Intel processor", "Intel 處理器的 Mac", [(".dmg", "disk image", "磁碟映像檔")]),
    ("linux-x64", "Linux x64 (Ubuntu 22.04+, Debian 12+, Fedora 36+)", "Linux x64(Ubuntu 22.04 以上、Debian 12 以上、Fedora 36 以上)",
     [(".AppImage", "AppImage", "AppImage"), (".deb", "Debian/Ubuntu package", "Debian/Ubuntu 套件"), (".tar.gz", "archive", "壓縮檔")]),
    ("linux-arm64", "Linux ARM64 (Ubuntu 24.04+, Raspberry Pi 5 with a 64-bit OS)",
     "Linux ARM64(Ubuntu 24.04 以上、裝 64 位元系統的 Raspberry Pi 5)",
     [(".AppImage", "AppImage", "AppImage"), (".deb", "Debian/Ubuntu package", "Debian/Ubuntu 套件"), (".tar.gz", "archive", "壓縮檔")]),
]


def file_names(version: str = __version__) -> list[str]:
    return [f"Argus-{version}-{tag}{ending}" for tag, _en, _zh, files in ROWS for ending, _a, _b in files]


def table(language: str = "en", version: str = __version__, missing: frozenset = frozenset()) -> str:
    """下載表格(Markdown)。missing 是還沒有上傳的檔名:那一格寫「即將提供」,不放連結。"""
    base = f"{PROJECT_URL}/releases/download/v{version}"
    en = language == "en"
    lines = ["| Your computer | Download (click to download) |" if en else "| 你的電腦 | 下載(點檔名直接下載) |", "| --- | --- |"]
    for tag, en_name, zh_name, files in ROWS:
        cells = []
        for ending, en_kind, zh_kind in files:
            name = f"Argus-{version}-{tag}{ending}"
            kind = en_kind if en else zh_kind
            cells.append(f"{kind}: coming soon" if en and name in missing else f"{kind}:即將提供" if name in missing
                         else f"[{name}]({base}/{name}) ({kind})" if en else f"[{name}]({base}/{name})({kind})")
        lines.append(f"| {en_name if en else zh_name} | " + "<br>".join(cells) + " |")
    lines.append("")
    if en:
        lines += ["**Which one is my computer?**",
                  "- **Windows:** Settings → System → About → *System type*. \"x64-based processor\" means x64; \"ARM-based processor\" means ARM64.",
                  "- **Mac:** Apple menu → About This Mac. *Chip: Apple M…* means Apple silicon; *Processor: Intel* means Intel.",
                  "- **Linux:** open a terminal and run `uname -m`.",
                  "  - `x86_64` means x64.",
                  "  - `aarch64` means ARM64.",
                  "- 32-bit systems are not supported: Qt 6, which Argus is built on, has no 32-bit version.",
                  "",
                  f"All files: [release page]({PROJECT_URL}/releases/tag/v{version}). "
                  f"Newer versions: [latest release]({PROJECT_URL}/releases/latest)."]
    else:
        lines += ["**怎麼看自己的電腦是哪一種?**",
                  "- **Windows:**設定 → 系統 → 關於 →「系統類型」。「x64 型處理器」是 x64;「ARM 型處理器」是 ARM64。",
                  "- **Mac:**蘋果選單 →「關於這台 Mac」。「晶片:Apple M…」是 Apple 晶片;「處理器:Intel」是 Intel。",
                  "- **Linux:**打開終端機,執行 `uname -m`。",
                  "  - 顯示 `x86_64` 是 x64。",
                  "  - 顯示 `aarch64` 是 ARM64。",
                  "- 不支援 32 位元的系統:Argus 用的 Qt 6 沒有 32 位元版。",
                  "",
                  f"全部檔案:[發行頁]({PROJECT_URL}/releases/tag/v{version})。之後的新版本:[最新版]({PROJECT_URL}/releases/latest)。"]
    return "\n".join(lines)


def targets() -> list[tuple[Path, str]]:
    out = [(ROOT / "README.md", "en"), (ROOT / "README.zh-TW.md", "zh")]
    for name in (f"v{__version__}.md", "latest.md"):
        path = ROOT / "docs" / "releases" / name
        out += [(path, "en"), (path, "zh")]
    return out


def update(text: str, language: str, block_index: int, missing: frozenset = frozenset()) -> str:
    """把第 block_index 個標記區塊換成表格(發行說明裡英文是第 0 個、中文是第 1 個)。"""
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    blocks = list(pattern.finditer(text))
    if len(blocks) <= block_index:
        raise SystemExit(f"找不到第 {block_index + 1} 個 {START} … {END} 區塊")
    block = blocks[block_index]
    return text[:block.start()] + f"{START}\n{table(language, missing=missing)}\n{END}" + text[block.end():]


def main() -> int:
    check = "--check" in sys.argv
    missing = frozenset(a.split("=", 1)[1] for a in sys.argv if a.startswith("--missing="))
    stale = []
    seen: dict[Path, int] = {}
    for path, language in targets():
        index = seen.get(path, 0)
        seen[path] = index + 1
        text = path.read_text(encoding="utf-8")
        new = update(text, language, index, missing)
        if new != text:
            stale.append(path.name)
            if not check:
                path.write_text(new, encoding="utf-8", newline="\n")
    if check and stale:
        print("下載表格不是最新的:" + "、".join(sorted(set(stale))) + "。請執行 python tools/download_table.py")
        return 1
    print("下載表格" + ("已更新:" + "、".join(sorted(set(stale))) if stale and not check else "都是最新的"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
