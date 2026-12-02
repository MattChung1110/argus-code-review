"""第 1 輪(修復輪):原始碼裡不能直接放看不見的控制字元(Trojan Source 類型的攻擊會用它讓程式「看起來」和實際不同)。"""
from pathlib import Path

from codereview.ai import guard

ROOT = Path(__file__).resolve().parents[1]
# 雙向控制字元、零寬字元、文字方向標記;要用的時候寫成 \u 跳脫,不能直接放進檔案
INVISIBLE = {chr(c) for c in [0x061C, *range(0x200B, 0x2010), *range(0x202A, 0x202F), *range(0x2066, 0x206A), 0xFEFF]}


def test_no_source_file_contains_invisible_control_characters():
    offenders = []
    for folder, patterns in (("src", ("*.py",)), ("ui", ("*.qml", "*.js")), ("scripts", ("*.py",)), ("tools", ("*.py",)),
                             ("tests", ("*.py",))):
        for pattern in patterns:
            for path in (ROOT / folder).rglob(pattern):
                if "fixtures" in path.parts or "__pycache__" in path.parts:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                found = sorted({f"U+{ord(ch):04X}" for ch in text if ch in INVISIBLE})
                if found:
                    offenders.append(f"{path.relative_to(ROOT)}: {', '.join(found)}")
    assert not offenders, offenders


def test_clean_still_removes_bidi_and_zero_width_characters():
    sneaky = "safe" + chr(0x202E) + "txt.exe" + chr(0x200B) + chr(0x2066) + "x" + chr(0x2069) + "\x07"
    assert guard.clean(sneaky, 100) == "safetxt.exex"
