"""介面翻譯:從 QML 的 qsTr 產生 .ts,填入翻譯,編成 .qm。

原文(qsTr 裡的字)是繁體中文,所以 zh_TW 不需要翻譯檔。
- 简体中文:用 OpenCC(tw2sp:台灣用語轉大陸用語)從原文自動轉。
- English:翻譯寫在 ui/i18n/en.json({原文: 英文}),人工維護;缺的會列出來,測試也會擋。
- 日本語、한국어、Español、Français、Deutsch、Português (Brasil):ui/i18n/<代碼>.json 與 backend_<代碼>.json;
  還沒翻的句子用英文(看不懂中文的人至少看得懂英文)。

用法:python tools/i18n.py           更新 .ts 並編出 .qm
      python tools/i18n.py --check   只檢查 en.json 有沒有缺、佔位符對不對
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
I18N = UI / "i18n"
EN_JSON = I18N / "en.json"
LANGS = {"en": "en", "zh_CN": "zh_CN", "ja": "ja", "ko": "ko", "es": "es", "fr": "fr", "de": "de", "pt_BR": "pt_BR"}
EXTRA = ("ja", "ko", "es", "fr", "de", "pt_BR")             # 第 32 代:這些語言的翻譯檔是 <代碼>.json
_PLACEHOLDER = re.compile(r"%\d")


def _tool(name: str) -> str:
    scripts = Path(sys.executable).parent / "Scripts"
    for folder in (scripts, Path(sys.executable).parent):
        exe = folder / f"{name}.exe"
        if exe.exists():
            return str(exe)
    return name


def qml_files() -> list[Path]:
    return sorted(p for p in UI.rglob("*.qml") if "mock" not in p.parts)


def sources_in(ts: Path) -> list[str]:
    seen: list[str] = []
    for message in ET.parse(ts).iter("message"):  # argus: ignore[B314] 讀的是 pyside6-lupdate 剛產生的翻譯檔
        text = message.findtext("source") or ""
        if text not in seen:
            seen.append(text)
    return seen


def check(english: dict[str, str], sources: list[str]) -> list[str]:
    problems = []
    for text in sources:
        if text not in english:
            problems.append(f"缺英文:{text[:60]!r}")
        elif sorted(_PLACEHOLDER.findall(text)) != sorted(_PLACEHOLDER.findall(english[text])):
            problems.append(f"佔位符不一致:{text[:60]!r}")
    return problems


def update_ts(lang: str) -> Path:
    ts = I18N / f"argus_{lang}.ts"
    subprocess.run([_tool("pyside6-lupdate"), *[str(p.relative_to(UI)) for p in qml_files()],
                    "-source-language", "zh_TW", "-target-language", LANGS[lang], "-no-obsolete", "-ts", str(ts.relative_to(UI))],
                   cwd=UI, check=True, capture_output=True)
    return ts


BACKEND_EN = I18N / "backend_en.json"


def backend_sources() -> list[str]:
    """後端送到介面的短標籤(介面用 Constants.tx 翻譯,情境 "Backend")。"""
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "tools"))
    import backend_labels

    known = json.loads(BACKEND_EN.read_text(encoding="utf-8"))
    return list(dict.fromkeys([*backend_labels.collect(), *known]))


def add_backend_context(ts: Path, sources: list[str]) -> None:
    tree = ET.parse(ts)  # argus: ignore[B314] 讀的是 pyside6-lupdate 剛產生的翻譯檔
    root = tree.getroot()
    for old in [c for c in root.findall("context") if c.findtext("name") == "Backend"]:
        root.remove(old)
    context = ET.SubElement(root, "context")
    ET.SubElement(context, "name").text = "Backend"
    for text in sources:
        message = ET.SubElement(context, "message")
        ET.SubElement(message, "source").text = text
        ET.SubElement(message, "translation").text = ""
    tree.write(ts, encoding="utf-8", xml_declaration=True)


def _extra_ts(code: str, labels: list[str], english: dict, backend_en: dict) -> Path:
    """一種新語言的 .ts:有翻譯的用翻譯,沒有的退回英文。"""
    own = json.loads((I18N / f"{code}.json").read_text(encoding="utf-8"))
    path = I18N / f"backend_{code}.json"
    own_backend = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    ts = update_ts(code)
    add_backend_context(ts, labels)
    fill(ts, lambda s: own.get(s) or own_backend.get(s) or english.get(s) or backend_en.get(s))
    return ts


def fill(ts: Path, translate) -> int:
    tree = ET.parse(ts)  # argus: ignore[B314] 讀的是 pyside6-lupdate 剛產生的翻譯檔
    missing = 0
    for message in tree.iter("message"):
        source = message.findtext("source") or ""
        node = message.find("translation")
        value = translate(source)
        if value is None:
            missing += 1
            node.set("type", "unfinished")
            node.text = ""
            continue
        node.attrib.pop("type", None)
        node.text = value
    tree.write(ts, encoding="utf-8", xml_declaration=True)
    return missing


def main(argv: list[str]) -> int:
    english = json.loads(EN_JSON.read_text(encoding="utf-8"))
    original = (I18N / "argus_en.ts").read_bytes() if (I18N / "argus_en.ts").is_file() else None
    ts_en = update_ts("en")
    problems = check(english, sources_in(ts_en))
    for line in problems:
        print(line)
    if "--check" in argv:
        # 只檢查:lupdate 為了列出句子改寫了 .ts(也拿掉了 Backend 情境),換回原本的內容
        if original is not None:
            ts_en.write_bytes(original)
        return 1 if problems else 0
    import opencc

    to_cn = opencc.OpenCC("tw2sp")
    labels = backend_sources()                      # 這裡會把 src 加進 sys.path,之後才能匯入 codereview
    from codereview.desktop.sentences import fix_simplified

    backend_en = json.loads(BACKEND_EN.read_text(encoding="utf-8"))
    missing_labels = [s for s in labels if s not in backend_en]
    for text in missing_labels:
        print(f"後端標籤缺英文:{text!r}")
    add_backend_context(ts_en, labels)
    fill(ts_en, lambda s: english.get(s) or backend_en.get(s))
    ts_cn = update_ts("zh_CN")
    add_backend_context(ts_cn, labels)
    fill(ts_cn, lambda s: fix_simplified(to_cn.convert(s)))      # 轉完再修正換錯的詞(見 sentences.CN_FIXES)
    problems += missing_labels
    extra = [_extra_ts(code, labels, english, backend_en) for code in EXTRA if (I18N / f"{code}.json").is_file()]
    for ts in (ts_en, ts_cn, *extra):
        subprocess.run([_tool("pyside6-lrelease"), str(ts), "-qm", str(ts.with_suffix(".qm"))], check=True, capture_output=True)
    print(f"完成:{len(sources_in(ts_en))} 句;英文缺 {len(problems)} 句")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
