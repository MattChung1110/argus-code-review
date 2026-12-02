"""軟體物料清單(SBOM):這個專案宣告用了哪些套件,用 CycloneDX 1.6 的 JSON 格式列出來。

OWASP Top 10:2025 把「軟體供應鏈失效」列為第三名;很多企業與政府的採購規範要求交付時附上 SBOM。
只列「專案自己宣告的」套件(requirements*.txt、pyproject.toml、package.json):這套工具不安裝、不解析相依樹,
所以間接相依的套件不在裡面。沒有鎖定版本的套件會列出來,但沒有版本號,並在 properties 裡註明。
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from codereview import __version__
from codereview.analyzers.deep_checks import declared_dependencies


def _npm_component(name: str, spec, scope: str) -> dict:
    """package.json 裡的一個相依套件。"""
    # 只有寫死的版本(1.2.3)才算鎖定,並寫進 purl。範圍(^1.2、>=1 <2、1.x)、latest、網址、workspace:
    # 這些不是一個確定的版本,和 pypi 一樣不寫版本,原本的寫法另外記下來
    spec_text = str(spec).strip()
    # 完整的 semver:預發布(-alpha-1、-beta.1)與建置資訊(+build.5)可以同時有;前面的 = 與 v 也是確切的版本
    exact = re.fullmatch(r"[=v]*(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)", spec_text)
    version = exact.group(1) if exact else ""
    purl_name = name.replace("@", "%40", 1) if name.startswith("@") else name
    purl = f"pkg:npm/{purl_name}" + (f"@{version}" if version else "")
    component = {"type": "library", "name": name, "bom-ref": purl, "purl": purl, "scope": scope,
                 "properties": [{"name": "codereview:declaredIn", "value": "package.json"},
                                {"name": "codereview:pinned", "value": "true" if exact else "false"},
                                {"name": "codereview:versionSpec", "value": spec_text}]}
    if version:
        component["version"] = version
    return component


def build(root: Path | str) -> dict:
    root = Path(root)
    components = []
    declared, dev, _found = declared_dependencies(root)
    for name, (file_name, _line, version) in sorted(declared.items()):
        component = {"type": "library", "name": name, "bom-ref": f"pkg:pypi/{name}" + (f"@{version}" if version else ""),
                     "purl": f"pkg:pypi/{name}" + (f"@{version}" if version else ""),
                     "scope": "optional" if name in dev else "required",
                     "properties": [{"name": "codereview:declaredIn", "value": file_name},
                                    {"name": "codereview:pinned", "value": "true" if version else "false"}]}
        if version:
            component["version"] = version
        components.append(component)
    package = root / "package.json"
    if package.is_file():
        try:
            data = json.loads(package.read_text(encoding="utf-8", errors="replace"))
        except ValueError:
            data = {}
        if not isinstance(data, dict):                  # 合法的 JSON 但不是物件
            data = {}
        seen = {c.get("bom-ref") for c in components}
        for group, scope in (("dependencies", "required"), ("devDependencies", "optional")):
            wanted = data.get(group)
            for name, spec in sorted(wanted.items() if isinstance(wanted, dict) else []):
                component = _npm_component(name, spec, scope)
                if component.get("bom-ref") in seen:   # 兩個群組都有同一個套件:bom-ref 不能重複,留 required 那一筆
                    continue
                seen.add(component.get("bom-ref"))
                components.append(component)
    components += _other_ecosystems(root, {c.get("bom-ref") for c in components})
    return {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json", "bomFormat": "CycloneDX", "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}", "version": 1,
        "metadata": {"timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
                     "tools": {"components": [{"type": "application", "name": "Argus", "version": __version__}]},
                     "component": {"type": "application", "name": root.resolve().name or "project",      # 傳進來的是 "." 時 root.name 是空的
                                   "bom-ref": f"project:{root.resolve().name or 'project'}"}},
        "components": components,
    }


def write(root: Path | str, target: Path | str) -> int:
    document = build(root)
    Path(target).write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(document["components"])


# 第 23 代:Rust、Go、Ruby、PHP、Dart 的套件也放進 SBOM(只讀宣告檔裡寫出來的名稱與版本)
_OTHER = {
    "Cargo.toml": ("cargo", re.compile(r"""^\s*([\w-]+)\s*=\s*(?:["']([^"']+)["']|\{[^}]*\bversion\s*=\s*["']([^"']+)["'])""", re.MULTILINE)),
    "go.mod": ("golang", re.compile(r"""^\s*(?:require\s+)?([\w.-]+\.[\w.-]+/[\w./-]+)\s+(v[\w.+-]+)""", re.MULTILINE)),
    "Gemfile": ("gem", re.compile(r"""^\s*gem\s+["']([\w-]+)["'](?:\s*,\s*["']([^"']+)["'])?""", re.MULTILINE)),
    "pubspec.yaml": ("pub", re.compile(r"""^  ([a-z_]\w*):\s*["']?([\^~>=<\d][^"'\s]*)?["']?\s*$""", re.MULTILINE)),
}
_NOT_PACKAGES = {"name", "version", "edition", "authors", "description", "license", "readme", "homepage", "repository",
                 "publish", "flutter", "sdk", "environment", "workspace", "resolver", "rust-version", "build", "default-run"}


def _other_ecosystems(root: Path, seen: set) -> list[dict]:
    from codereview.analyzers.package_checks import manifests

    out = []
    for path in manifests(root):
        if path.name == "composer.json":
            pairs = _composer(path)
            kind = "composer"
        elif path.name in _OTHER:
            kind, pattern = _OTHER[path.name]
            text = path.read_text(encoding="utf-8", errors="replace")[:1_000_000]
            pairs = [(m[0], next((v for v in m[1:] if v), "")) for m in pattern.findall(text)]
        else:
            continue
        for name, version in pairs:
            if name in _NOT_PACKAGES:
                continue
            ref = f"pkg:{kind}/{name}" + (f"@{version}" if version and version[0].isdigit() or version.startswith("v") else "")
            if ref in seen:
                continue
            seen.add(ref)
            component = {"type": "library", "name": name, "bom-ref": ref, "purl": ref, "scope": "required",
                         "properties": [{"name": "codereview:declaredIn", "value": path.relative_to(root).as_posix()}]}
            if version:
                component["version"] = version
            out.append(component)
    return out


def _composer(path: Path) -> list[tuple[str, str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return []
    wanted = data.get("require") if isinstance(data, dict) else None
    return [(n, str(v)) for n, v in (wanted.items() if isinstance(wanted, dict) else []) if "/" in n]
