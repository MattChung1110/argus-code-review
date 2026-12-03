"""各語言的套件宣告與鎖定檔(第 23 代)。整個專案看一次(不是一個檔案一個檔案看),只讀檔案、不安裝也不連網路。

  PKG001  有套件宣告卻沒有鎖定檔(每次安裝可能拿到不同的版本)
  PKG002  從不安全(http、git://)或額外的套件庫安裝(--extra-index-url 會讓同名的公開套件蓋掉公司內部的,依賴混淆)
  PKG003  套件的版本是 *、latest、any 或 dev-master(任何版本都會被裝進來)
  PKG004  安裝時會執行的指令稿裡下載或執行外部的東西(npm 的 preinstall / postinstall、Composer 的 post-install-cmd)
  PKG005  鎖定的版本是已知被入侵、被植入惡意程式的版本(內建一份公開事件的清單,不連網路)
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from codereview.models import Finding, Severity

# (宣告檔, 可以算數的鎖定檔, 生態系的名稱, 安裝時產生鎖定檔的指令)
ECOSYSTEMS = (
    ("package.json", ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json", "bun.lockb", "bun.lock"), "npm",
     "npm install(會產生 package-lock.json)"),
    ("Cargo.toml", ("Cargo.lock",), "Cargo", "cargo generate-lockfile"),
    ("Gemfile", ("Gemfile.lock",), "Bundler", "bundle lock"),
    ("composer.json", ("composer.lock",), "Composer", "composer update --lock"),
    ("go.mod", ("go.sum",), "Go", "go mod tidy"),
    ("pubspec.yaml", ("pubspec.lock",), "pub", "dart pub get"),
    ("Pipfile", ("Pipfile.lock",), "Pipenv", "pipenv lock"),
    ("mix.exs", ("mix.lock",), "Mix", "mix deps.get"),
)
# 子資料夾也找,但不進套件、建置、版本控制的資料夾
SKIP_DIRS = {"node_modules", ".git", "vendor", "target", "dist", "build", ".venv", "venv", "__pycache__", ".tox",
             "site-packages", "dist-packages", ".dart_tool"}
MAX_MANIFESTS = 200


def manifests(root: Path) -> list[Path]:
    """專案裡的宣告檔(最多 MAX_MANIFESTS 個,淺的先)。"""
    names = {name for name, *_rest in ECOSYSTEMS}
    found: list[Path] = []
    from codereview.discovery import prune_default

    for dirpath, dirnames, filenames in os.walk(root):          # 不走進 node_modules 這類資料夾(可能有幾十萬個檔案)
        prune_default(dirpath, dirnames)                        # 第 38 代:和檢測同一套預設略過的資料夾
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") or d in (".circleci",))
        found += [Path(dirpath) / name for name in sorted(filenames) if name in names]
        if len(found) >= MAX_MANIFESTS:
            break
    return sorted(found, key=lambda p: (len(p.parts), str(p)))[:MAX_MANIFESTS]


def _finding(rule: str, severity: Severity, title: str, message: str, risk: str, suggestion: str, path: str, line: int,
             snippet: str, cwe: str = "") -> Finding:
    return Finding(rule_id=rule, source="supply", category="security", severity=severity, title=title, message=message,
                   risk=risk, suggestion=suggestion, cwe=cwe, file_path=path, line_start=line, line_end=line, snippet=snippet[:200])


def missing_lockfiles(root: Path, found: list[Path]) -> list[Finding]:
    """PKG001:宣告檔旁邊(或上層的工作區)沒有鎖定檔。Cargo 的函式庫(只有 [lib])依慣例不放 Cargo.lock,不報。"""
    out = []
    for path in found:
        spec = next(item for item in ECOSYSTEMS if item[0] == path.name)
        _name, locks, ecosystem, command = spec
        if any((folder / lock).is_file() for folder in (path.parent, *path.parent.parents) if root in (folder, *folder.parents)
               for lock in locks):
            continue
        if path.name == "Cargo.toml" and _cargo_library(path):
            continue
        relative = path.relative_to(root).as_posix()
        out.append(_finding("PKG001", Severity.LOW, f"{ecosystem} 的套件沒有鎖定檔", f"{relative} 旁邊找不到 {' 或 '.join(locks[:2])}。",
                            "每次安裝都可能拿到不同的版本:今天能跑的程式明天可能壞掉,被入侵的新版本也會自動被裝進來。",
                            f"執行 {command},把鎖定檔一起提交。", relative, 1, path.name, "CWE-1104"))
    return out


def _cargo_library(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "[lib]" in text and "[[bin]]" not in text and not (path.parent / "src" / "main.rs").is_file()


# (檔名的樣式, 這一行的樣式, 嚴重度, 說明)
_SOURCE_RULES = (
    (r"requirements[\w.-]*\.txt|constraints[\w.-]*\.txt", r"^\s*--extra-index-url\b", Severity.MEDIUM,
     "--extra-index-url 會同時查公開的 PyPI:有人在 PyPI 上放同名的套件、版本號更大時,會蓋掉公司內部的套件(依賴混淆)"),
    (r"requirements[\w.-]*\.txt|constraints[\w.-]*\.txt", r"^\s*(?:--index-url|-i|--find-links|-f)\s+http://|^\s*--trusted-host\b", Severity.MEDIUM,
     "從沒有加密(http)或不驗證憑證的套件庫下載,套件可以在路上被換掉"),
    (r"package\.json", r"""["'](?:git\+)?(?:http|git)://""", Severity.MEDIUM, "套件從沒有加密的網址或 git:// 下載,可以在路上被換掉"),
    (r"\.npmrc|\.yarnrc(?:\.yml)?", r"^\s*(?:registry|npmRegistryServer)\s*[=:]\s*[\"']?http://|^\s*strict-ssl\s*=\s*false", Severity.MEDIUM,
     "npm 的套件庫沒有加密或不驗證憑證,套件可以在路上被換掉"),
    (r"Gemfile", r"""^\s*source\s+["']http://|\bgit:\s*["'](?:http|git)://""", Severity.MEDIUM, "Ruby 套件從沒有加密的來源下載"),
    (r"composer\.json", r"""["']url["']\s*:\s*["']http://|["']secure-http["']\s*:\s*false""", Severity.MEDIUM, "Composer 允許沒有加密的套件來源"),
    (r"Cargo\.toml", r"""\bgit\s*=\s*["'](?:http|git)://""", Severity.MEDIUM, "Rust 套件從沒有加密的 git 網址下載"),
    (r"pubspec\.yaml", r"""^\s*(?:hosted|url)\s*:\s*["']?http://""", Severity.MEDIUM, "Dart 套件從沒有加密的來源下載"),
)


def insecure_sources(root: Path, found: list[Path]) -> list[Finding]:
    """PKG002。看宣告檔與根目錄的 requirements*.txt、.npmrc、.yarnrc。"""
    extra = [path for pattern in ("requirements*.txt", "constraints*.txt", ".npmrc", ".yarnrc", ".yarnrc.yml") for path in root.glob(pattern)]
    out = []
    for path in sorted(set(found) | set(extra)):
        rules = [rule for rule in _SOURCE_RULES if re.fullmatch(rule[0], path.name)]
        if not rules:
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[:5000]
        except OSError:
            continue
        relative = path.relative_to(root).as_posix()
        for number, line in enumerate(lines, 1):
            for _name, pattern, severity, why in rules:
                if re.search(pattern, line.split(" #", 1)[0]):
                    out.append(_finding("PKG002", severity, "套件從不安全或額外的來源安裝", f"{relative} 第 {number} 行:{why}。",
                                        "被換掉的套件會在安裝時、或在你的程式裡執行任意程式碼。",
                                        "只用 https 的套件庫;內部套件用 --index-url 指向公司的套件庫(由它代理公開的),不要 --extra-index-url。",
                                        relative, number, line.strip(), "CWE-494"))
                    break
    return out


_ANY_VERSION = {"*", "latest", "x", "any", "dev-master", "dev-main", ""}


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:2_000_000]
    except OSError:
        return ""


def _json_versions(text: str, groups: tuple[str, ...]) -> list[tuple[str, str]]:
    try:
        data = json.loads(text)
    except ValueError:
        return []
    out = []
    for group in groups:
        wanted = data.get(group) if isinstance(data, dict) else None
        if isinstance(wanted, dict):
            out += [(str(name), str(spec).strip()) for name, spec in wanted.items()]
    return out


def _declared_versions(path: Path, text: str) -> list[tuple[str, str]]:
    """(套件, 寫的版本)。只讀宣告檔裡直接寫出來的版本。"""
    if path.name == "package.json":
        return _json_versions(text, ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"))
    if path.name == "composer.json":
        return [(n, v) for n, v in _json_versions(text, ("require", "require-dev")) if "/" in n]
    if path.name == "Cargo.toml":
        return re.findall(r"""^\s*([\w-]+)\s*=\s*["']([^"']*)["']\s*$""", text, re.MULTILINE) + \
            re.findall(r"""^\s*([\w-]+)\s*=\s*\{[^}]*\bversion\s*=\s*["']([^"']*)["']""", text, re.MULTILINE)
    if path.name == "pubspec.yaml":
        return re.findall(r"""^\s{2}([a-z_][\w]*)\s*:\s*["']?(any)["']?\s*$""", text, re.MULTILINE)
    return []


def any_versions(root: Path, found: list[Path]) -> list[Finding]:
    """PKG003。"""
    out = []
    for path in found:
        text = _read(path)
        relative = path.relative_to(root).as_posix()
        for name, spec in _declared_versions(path, text):
            if spec.lower() not in _ANY_VERSION or name in ("edition", "name", "version", "php"):
                continue
            line = next((i for i, row in enumerate(text.splitlines(), 1) if name in row), 1)
            out.append(_finding("PKG003", Severity.MEDIUM, f"套件 {name} 的版本是「{spec or '空的'}」",
                                f"{relative} 第 {line} 行:任何版本都會被裝進來,包括明天才發佈、可能被入侵的版本。",
                                "發佈者的帳號被盜、或套件被惡意接手時,下一次安裝就會裝到惡意的版本。",
                                "寫出明確的版本範圍(例如 ^1.4.0),並提交鎖定檔。", relative, line,
                                f"{name}: {spec}", "CWE-1104"))
    return out


_INSTALL_HOOKS = {"package.json": ("scripts", ("preinstall", "install", "postinstall", "prepare", "prepublish")),
                  "composer.json": ("scripts", ("pre-install-cmd", "post-install-cmd", "pre-update-cmd", "post-update-cmd",
                                                "post-autoload-dump"))}
_RISKY_HOOK = re.compile(r"""\b(?:curl|wget|Invoke-WebRequest|iwr)\b|https?://|\bnode\s+-e\b|\b(?:ba)?sh\s+-c\b|\beval\b|"""
                         r"""\bpowershell\b.*-enc|\bbase64\s+(?:-d|--decode)""", re.IGNORECASE)


def install_hooks(root: Path, found: list[Path]) -> list[Finding]:
    """PKG004:別人 npm install / composer install 你的專案(或你的套件)時會自動執行的指令裡,下載或執行外部的東西。"""
    out = []
    for path in found:
        if path.name not in _INSTALL_HOOKS:
            continue
        group, hooks = _INSTALL_HOOKS[path.name]
        text = _read(path)
        try:
            scripts = json.loads(text).get(group) or {}
        except (ValueError, AttributeError):
            continue
        relative = path.relative_to(root).as_posix()
        for hook in hooks:
            commands = scripts.get(hook) if isinstance(scripts, dict) else None
            for command in commands if isinstance(commands, list) else [commands] if isinstance(commands, str) else []:
                if isinstance(command, str) and _RISKY_HOOK.search(command):
                    line = next((i for i, row in enumerate(text.splitlines(), 1) if f'"{hook}"' in row), 1)
                    out.append(_finding("PKG004", Severity.MEDIUM, f"安裝時會執行的 {hook} 指令下載或執行外部的東西",
                                        f"{relative} 第 {line} 行:{command[:120]}",
                                        "每個安裝這個專案(或套件)的人、以及 CI,都會在安裝時自動執行它;下載的內容被換掉時就是供應鏈攻擊。",
                                        "把下載與執行改成明確的建置步驟,並驗證雜湊值;不需要的安裝掛勾拿掉。",
                                        relative, line, f'"{hook}": "{command[:150]}"', "CWE-506"))
    return out


# 公開過的供應鏈事件:被盜帳號發佈、或被惡意接手後放進惡意程式的版本。只收有明確版本、各家資安公告都寫過的。
# 「*」表示整個套件都是惡意的(打字搶註)。這份清單一定不完整,只是基本的防線;完整的請用 OSV-Scanner。
KNOWN_BAD = {
    "npm": {"event-stream": {"3.3.6"}, "flatmap-stream": {"*"}, "ua-parser-js": {"0.7.29", "0.8.0", "1.0.0"},
            "coa": {"2.0.3", "2.0.4", "2.1.1", "2.1.3", "3.0.1", "3.1.3"}, "rc": {"1.2.9", "1.3.9", "2.3.9"},
            "colors": {"1.4.1", "1.4.2"}, "faker": {"6.6.6"}, "node-ipc": {"10.1.1", "10.1.2"}, "eslint-scope": {"3.7.2"},
            "eslint-config-eslint": {"5.0.2"}, "crossenv": {"*"}, "cross-env.js": {"*"}},
    "pypi": {"ctx": {"0.2.2", "0.2.6"}, "jeIlyfish": {"*"}, "python3-dateutil": {"*"}, "colourama": {"*"}},
    "rubygems": {"rest-client": {"1.6.10", "1.6.11", "1.6.12", "1.6.13"}, "strong_password": {"0.0.7"},
                 "bootstrap-sass": {"3.2.0.3"}},
    "cargo": {"rustdecimal": {"*"}},
}


def _files_named(root: Path, name: str) -> list[Path]:
    """專案裡叫這個名字的檔案(不走進 node_modules 這類資料夾;最多 50 個)。"""
    from codereview.discovery import prune_default

    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        prune_default(dirpath, dirnames)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        if name in filenames:
            found.append(Path(dirpath) / name)
        if len(found) >= 50:
            break
    return sorted(found)


def _locked(root: Path) -> list[tuple[str, str, str, str]]:
    """鎖定檔(與 requirements 的 ==)裡的 (生態系, 套件, 版本, 檔案)。"""
    out = []
    for path in _files_named(root, "package-lock.json"):
        try:
            packages = json.loads(_read(path)).get("packages") or {}
        except (ValueError, AttributeError):
            continue
        for key, info in packages.items():
            if key and isinstance(info, dict) and info.get("version"):
                out.append(("npm", key.rsplit("node_modules/", 1)[-1], str(info["version"]), path.relative_to(root).as_posix()))
    for path in _files_named(root, "yarn.lock"):
        for name, version in re.findall(r'^"?(@?[^@\s"]+)@[^\n]*\n\s+version:?\s+"?([^"\s]+)', _read(path), re.MULTILINE):
            out.append(("npm", name, version, path.relative_to(root).as_posix()))
    for path in _files_named(root, "Gemfile.lock"):
        for name, version in re.findall(r"^    ([\w.-]+) \(([\w.]+)\)", _read(path), re.MULTILINE):
            out.append(("rubygems", name, version, path.relative_to(root).as_posix()))
    for path in _files_named(root, "Cargo.lock"):
        for name, version in re.findall(r'name = "([\w-]+)"\nversion = "([^"]+)"', _read(path)):
            out.append(("cargo", name, version, path.relative_to(root).as_posix()))
    for path in sorted(root.glob("requirements*.txt")):
        for name, version in re.findall(r"^([A-Za-z0-9._-]+)\s*==\s*([\w.]+)", _read(path), re.MULTILINE):
            out.append(("pypi", name, version, path.relative_to(root).as_posix()))
    return out


def known_bad(root: Path) -> list[Finding]:
    """PKG005。"""
    out = []
    for ecosystem, name, version, relative in _locked(root):
        bad = KNOWN_BAD.get(ecosystem, {}).get(name)
        if not bad or not ("*" in bad or version in bad):
            continue
        text = _read(root / relative)
        line = next((i for i, row in enumerate(text.splitlines(), 1) if name in row), 1)
        what = "整個套件都是惡意的(搶註相似的名稱)" if "*" in bad else f"{version} 是已知被植入惡意程式的版本"
        out.append(_finding("PKG005", Severity.CRITICAL, f"{name} {version} 是已知被入侵的版本",
                            f"{relative} 第 {line} 行:{what}({ecosystem})。",
                            "這些版本在公開的事件裡被放進竊取密碼、挖礦或破壞資料的程式;裝過的電腦與 CI 都要當成已經被入侵。",
                            "立刻改用乾淨的版本並重新產生鎖定檔;檢查裝過的電腦與 CI,更換那段時間用過的金鑰與密碼。",
                            relative, line, f"{name}@{version}", "CWE-506"))
    return out


def findings(root: Path | str) -> list[Finding]:
    root = Path(root).resolve()
    found = manifests(root)
    return missing_lockfiles(root, found) + insecure_sources(root, found) + any_versions(root, found) + install_hooks(root, found) \
        + known_bad(root)
