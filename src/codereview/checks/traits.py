"""專案具備哪些條件(有沒有 requirements.txt、Dockerfile、測試檔等)。

檢測前的預估與檢測本身都用同一個函式,所以「會不會執行」和「實際有沒有執行」的判斷一致。
"""
from __future__ import annotations

from pathlib import Path

from codereview.analyzers.config_checks import kind_of
from codereview.analyzers.hygiene import is_test_path
from codereview.discovery import CODE_LANGUAGES, read_text
from codereview.models import SourceFile

LOCKFILES = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock", "requirements.txt",
             "go.sum", "go.mod", "pom.xml", "gradle.lockfile", "packages.lock.json", "composer.lock", "Gemfile.lock",
             "Cargo.lock")


def config_kinds(root: Path, files: list[SourceFile], sources: dict[str, str] | None = None) -> dict[str, str]:
    """{路徑: 設定檔種類},只包含認得的設定檔。"""
    kinds = {}
    for f in files:
        if f.language not in ("dockerfile", "yaml", "terraform", "env"):
            continue
        text = sources.get(f.path) if sources is not None else None     # 讀不到、沒收進來的設定檔:退回自己讀
        if text is None:
            text = read_text(root, f.path) if f.language == "yaml" else ""
        kind = kind_of(f.path, f.language, text)
        if kind:
            kinds[f.path] = kind
    return kinds


def project_traits(root: Path | str, files: list[SourceFile], sources: dict[str, str] | None = None) -> set[str]:
    root = Path(root)
    has = set(config_kinds(root, files, sources).values())
    if (root / "requirements.txt").is_file() or (root / "requirements-dev.txt").is_file():
        has.add("requirements")
    if (root / "package-lock.json").is_file():
        has.add("package-lock")
    if any((root / name).is_file() for name in LOCKFILES):
        has.add("lockfile")
    if (root / ".git").exists():
        has.add("git")
    if (root / "config" / "routes.rb").is_file():
        has.add("rails")
    if any(is_test_path(f.path) for f in files if f.language in CODE_LANGUAGES):
        has.add("tests")
    return has
