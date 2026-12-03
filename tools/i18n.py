"""介面翻譯:從 QML 的 qsTr 產生 .ts,填入翻譯,編成 .qm。

原文(qsTr 裡的字)是繁體中文,所以 zh_TW 不需要翻譯檔。
- 简体中文:用 OpenCC(tw2sp:台灣用語轉大陸用語)從原文自動轉。
- English:翻譯寫在 ui/i18n/en.json({原文: 英文}),人工維護;缺的會列出來,測試也會擋。
- 日本語、한국어、Español、Français、Deutsch、Português (Brasil):ui/i18n/<代碼>.json 與 backend_<代碼>.json;
  還沒翻的句子用英文(看不懂中文的人至少看得懂英文)。
- 單數與複數:qsTr("%n 個問題", "", n) 的翻譯寫成清單 ["%n issue", "%n issues"](單數、複數);只有一種形式的語言寫字串。

用法:python tools/i18n.py           更新 .ts 並編出 .qm
      python tools/i18n.py --check   只檢查 en.json 有沒有缺、佔位符對不對,以及每種語言單複數的形式數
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


def _forms(value) -> list[str]:
    """一句翻譯的各個形式:單數與複數的句子是清單,其他是一個字串。"""
    return list(value) if isinstance(value, list) else [value]


def numerus_in(ts: Path) -> list[str]:
    """qsTr("%n …", "", n) 的句子(lupdate 標成 numerus="yes")。"""
    seen: list[str] = []
    for message in ET.parse(ts).iter("message"):  # argus: ignore[B314] 讀的是 pyside6-lupdate 剛產生的翻譯檔
        text = message.findtext("source") or ""
        if message.get("numerus") == "yes" and text not in seen:
            seen.append(text)
    return seen


# 每種語言「%n 個」要寫幾個形式(和 Qt 的規則一樣):英、法、德、西、葡 [單數, 複數];日文、韓文只有一種,寫字串。
# 简体中文從原文自動轉,不用寫。R1-1
PLURAL_FORMS = {"en": 2, "fr": 2, "de": 2, "es": 2, "pt_BR": 2, "ja": 1, "ko": 1}


def check_plural_forms(numerus: list[str], tables: dict[str, dict]) -> list[str]:
    """每一句 %n 的翻譯在每種語言都有對的形式數:兩種形式的語言要有 [單數, 複數] 而且兩個不一樣(真的翻了單數),
    原文有 %n 的每個形式都要有 %n;一種形式的語言寫一個字串。"""
    problems = []
    for code, count in PLURAL_FORMS.items():
        table = tables.get(code)
        if table is None:
            continue
        for text in numerus:
            value = table.get(text)
            if value is None:
                problems.append(f"{code} 缺單複數的翻譯:{text[:60]!r}")
                continue
            forms = _forms(value)
            if count == 1 and isinstance(value, list) or len(forms) != count:
                problems.append(f"{code} 的單複數要有 {count} 個形式:{text[:60]!r}")
            elif count == 2 and forms[0] == forms[1]:
                problems.append(f"{code} 的單數和複數一樣(單數還沒翻):{text[:60]!r}")
            elif "%n" in text and any("%n" not in form for form in forms):
                problems.append(f"{code} 的單複數少了 %n:{text[:60]!r}")
    return problems


def language_tables() -> dict[str, dict]:
    """en.json 與 ja、ko、es、fr、de、pt_BR 的翻譯檔(有的才讀)。"""
    out = {"en": json.loads(EN_JSON.read_text(encoding="utf-8"))}
    for code in EXTRA:
        path = I18N / f"{code}.json"
        if path.is_file():
            out[code] = json.loads(path.read_text(encoding="utf-8"))
    return out


def check(english: dict[str, str], sources: list[str]) -> list[str]:
    problems = []
    for text in sources:
        if text not in english:
            problems.append(f"缺英文:{text[:60]!r}")
        elif any(sorted(_PLACEHOLDER.findall(text)) != sorted(_PLACEHOLDER.findall(form))
                 for form in _forms(english[text])):          # 單數、複數:每個形式都要有同樣的佔位符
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
    fill(ts, lambda s: own.get(s) or own_backend.get(s) or english.get(s) or backend_en.get(s),
         lambda s: own_backend.get(s) or own.get(s) or backend_en.get(s) or english.get(s))
    return ts


def fill(ts: Path, translate, backend=None) -> int:
    """填翻譯。backend 是 Backend 情境(Constants.tx)用的翻譯:同一個原文在後端標籤與介面上意思可能不同
    (例如「新增」是狀態「New」,按鈕是「Add」),所以 Backend 情境先用後端標籤的翻譯。"""
    tree = ET.parse(ts)  # argus: ignore[B314] 讀的是 pyside6-lupdate 剛產生的翻譯檔
    missing = 0
    for context in tree.getroot().iter("context"):
        pick = backend if backend is not None and context.findtext("name") == "Backend" else translate
        for message in context.iter("message"):
            missing += _fill_one(message, pick)
    tree.write(ts, encoding="utf-8", xml_declaration=True)
    return missing


def _fill_one(message, translate) -> int:
    source = message.findtext("source") or ""
    node = message.find("translation")
    value = translate(source)
    if value is None:
        node.set("type", "unfinished")
        node.text = ""
        return 1
    node.attrib.pop("type", None)
    forms = node.findall("numerusform")
    if message.get("numerus") == "yes" and forms:
        # 單數與複數(第 37 代):qsTr("%n 個問題", "", n) 的翻譯寫成清單 [單數, 複數];
        # 語言只有一種形式(日文、韓文、簡體中文)時用複數那一個,形式比翻譯多時重複最後一個
        parts = _forms(value)
        for i, form in enumerate(forms):
            form.text = parts[-1] if len(forms) == 1 else parts[min(i, len(parts) - 1)]
        return 0
    node.text = _forms(value)[-1]
    return 0


def main(argv: list[str]) -> int:
    english = json.loads(EN_JSON.read_text(encoding="utf-8"))
    original = (I18N / "argus_en.ts").read_bytes() if (I18N / "argus_en.ts").is_file() else None
    ts_en = update_ts("en")
    problems = check(english, sources_in(ts_en)) + check_plural_forms(numerus_in(ts_en), language_tables())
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
    fill(ts_en, lambda s: english.get(s) or backend_en.get(s), lambda s: backend_en.get(s) or english.get(s))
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
