"""開源前的防護:公開版(.publicignore 以外的檔案)裡不能有作者電腦的路徑、真實專案的名稱、真的金鑰。"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 作者真實專案與開發環境的名稱:只放雜湊(sha256 的前 20 碼,名稱轉小寫),公開版裡看不出是哪些名稱。
# 檢查時把每個檔案裡的每個「字」(英數字與底線)算雜湊比對。
_PRIVATE_NAME_HASHES = {
    "f540de56e62bb5389c80", "6f1f6865190605620381", "069cde71b2c721fced69", "61146408b380bb28899c",
    "0f281eeb65ca85a23ad2", "332d86601987bd0f5987", "d0cae3ddabd6e13bcf64", "f62bbffc97c1e26afbc3",
}
PRIVATE = {
    "作者電腦的使用者資料夾": re.compile(r"(?i)C:[\\/]+Users[\\/]+(?!(?:alice|bob|you|me|name|USERNAME|Public|某人|<|%|\{|\$))[A-Za-z0-9._-]+"),
    "作者電腦的專案資料夾": re.compile(r"(?i)C:[\\/]+" + "PYTHON" + "PJ"),
    "作者電腦的 Anaconda 資料夾": re.compile("ana" + "conda3"),
}


def private_names(text: str) -> list[str]:
    """文字裡出現的私人名稱(用雜湊比對)。"""
    import hashlib

    return sorted({word for word in set(re.findall(r"[A-Za-z0-9_]{6,}", text))
                   if hashlib.sha256(word.lower().encode()).hexdigest()[:20] in _PRIVATE_NAME_HASHES})
TEXT_SUFFIXES = {".py", ".qml", ".js", ".md", ".txt", ".toml", ".json", ".yml", ".yaml", ".ts", ".ps1", ".bat", ".spec",
                 ".cfg", ".ini", ".qmlproject", ".conf", ".frag", ".html", ".css", ".xml", ".csv", ""}


def public_prefixes() -> list[str]:
    lines = (ROOT / ".publicignore").read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def public_files() -> list[str]:
    """公開版會有的檔案:追蹤中的檔案扣掉 .publicignore 列的(沒有 git 時走資料夾)。"""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        names = [n for n in out.decode("utf-8").split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", ".venv", "build", "dist", "__pycache__", ".pytest_cache", ".ruff_cache"}
        names = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
                 if p.is_file() and not skip & set(p.relative_to(ROOT).parts)]
    prefixes = public_prefixes()
    return [n for n in names if not any(n == p.rstrip("/") or n.startswith(p) for p in prefixes)]


def test_publicignore_lists_the_internal_folders():
    prefixes = public_prefixes()
    for folder in ("docs/evolution/", "docs/fix-reports/", "docs/trust/", "docs/release/", "docs/superpowers/", "scripts/evolve/"):
        assert folder in prefixes
    files = public_files()
    assert "README.md" in files and "LICENSE" in files and "src/codereview/__init__.py" in files
    assert not any(n.startswith("docs/evolution/") for n in files)


def test_public_files_have_no_private_information():
    problems = []
    for name in public_files():
        path = ROOT / name
        if path.suffix.lower() not in TEXT_SUFFIXES or name == "tests/test_open_source.py" or not path.is_file():
            continue
        text = path.read_bytes().decode("utf-8", "replace")
        for label, pattern in PRIVATE.items():
            match = pattern.search(text)
            if match:
                problems.append(f"{name}:{text[:match.start()].count(chr(10)) + 1} {label}:{match.group(0)}")
        problems += [f"{name} 真實專案或開發環境的名稱:{word}" for word in private_names(text)]
    assert problems == []


def test_private_name_check_catches_a_listed_name(monkeypatch):
    import hashlib

    # 用一個假名稱確認比對方式有效(真的名稱不能寫進公開的檔案)
    fake = hashlib.sha256(b"secretproject_x").hexdigest()[:20]
    monkeypatch.setitem(globals(), "_PRIVATE_NAME_HASHES", _PRIVATE_NAME_HASHES | {fake})
    assert private_names("open SecretProject_X/main.py") == ["SecretProject_X"]
    assert private_names("a SecretProject_Y here") == [] and len(_PRIVATE_NAME_HASHES) == 9


def test_gitignore_keeps_private_data_out():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for needle in (".idea/", "*.db", "*.sqlite", "*.log", ".env", "*.pem", "samples/", "key_*.bin", "claude_key.bin"):
        assert needle in ignore
    assert "!tests/fixtures/**/.env" in ignore          # 測試用的假 .env 照樣追蹤


def test_screenshots_with_private_information_stay_out_of_the_public_version():
    files = public_files()
    for name in ("trust-4-audit.png", "modules-v20_history_runs.png", "scope-v21_db_3d.png", "scan-graph-before-after.png"):
        assert f"docs/screenshots/{name}" not in files
    assert "docs/screenshots/overview.png" in files and "docs/screenshots/projects.png" in files


def test_pinned_requirements_cover_every_dependency():
    """陌生人 clone 下來照 requirements*.txt 裝,版本固定,而且 pyproject 的每個依賴都在裡面。"""
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    runtime = (ROOT / "requirements.txt").read_text(encoding="ascii").splitlines()
    dev = (ROOT / "requirements-dev.txt").read_text(encoding="ascii").splitlines()
    pins = {line.split("==")[0] for line in runtime + dev if "==" in line}
    assert all("==" in line for line in runtime + dev if line and not line.startswith(("#", "-r ")))
    assert "-r requirements.txt" in dev
    for raw in project["dependencies"] + project["optional-dependencies"]["dev"]:
        name = re.split(r"[<>=!~ ;\[]", raw, maxsplit=1)[0].lower().replace("_", "-")
        assert name in pins, name
    assert {"pytest", "pyinstaller", "coverage"} <= pins


def test_setup_script_needs_no_particular_environment():
    script = (ROOT / "scripts" / "setup.ps1").read_bytes()
    script.decode("ascii")                               # Windows PowerShell 5.1 用系統編碼讀沒有 BOM 的檔案
    text = script.decode("ascii")
    assert "-m venv .venv" in text and "requirements-dev.txt" in text and "--no-deps -e ." in text
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert r"scripts\setup.ps1" in readme and r".venv\Scripts\python.exe main.py" in readme


def test_community_files_point_to_the_right_places():
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    conduct = (ROOT / "CODE_OF_CONDUCT.md").read_text(encoding="utf-8")
    assert "mattchung1110@gmail.com" in security and "do not open a public issue" in security
    assert "mattchung1110@gmail.com" in conduct
    assert r"scripts\setup.ps1" in contributing and "tools/i18n.py" in contributing and "tools/pin_requirements.py" in contributing
    for name in ("SECURITY.md", "CODE_OF_CONDUCT.md", "LICENSE", "CHANGELOG.md"):
        assert f"]({name})" in contributing


def test_changelog_templates_and_third_party_notices():
    import yaml

    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    from codereview import __version__

    assert "## [Unreleased]" in changelog and f"## [{__version__}]" in changelog
    templates = ROOT / ".github" / "ISSUE_TEMPLATE"
    for name in ("bug_report.yml", "false_positive.yml", "feature_request.yml", "config.yml"):
        data = yaml.safe_load((templates / name).read_text(encoding="utf-8"))
        assert data
    assert "SECURITY.md" in (templates / "config.yml").read_text(encoding="utf-8")
    assert "pytest" in (ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert notices.startswith("# Third-party notices") and "LGPL-3.0" in notices
    pinned = {line.split("==")[0] for line in (ROOT / "requirements.txt").read_text(encoding="ascii").splitlines() if "==" in line}
    listed = {line.split("|")[1].strip().lower().replace("_", "-") for line in notices.splitlines()
              if line.startswith("| ") and not line.startswith("| Component")}
    assert pinned <= listed, pinned - listed                 # 每個會裝的套件都在第三方清單裡


def test_github_actions_runs_tests_self_scan_and_packaging_on_windows():
    import yaml

    flow = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    jobs = flow["jobs"]
    assert set(jobs) == {"test", "self-scan", "package", "test-linux", "package-linux"}
    assert all(job["runs-on"] == ("ubuntu-22.04" if name.endswith("-linux") else "windows-latest") for name, job in jobs.items())
    assert jobs["package-linux"]["needs"] == "test-linux"
    commands = {name: "\n".join(step.get("run", "") for step in job["steps"]) for name, job in jobs.items()}
    assert "requirements-dev.txt" in commands["test"] and "pytest" in commands["test"]
    lint = "python -m ruff check --isolated --select E4,E7,E9,F,B src"
    assert lint in commands["test"] and lint in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "scripts/self_scan.py" in commands["self-scan"] and (ROOT / "scripts" / "self_scan.py").is_file()
    assert "packaging/build.py" in commands["package"] and jobs["package"]["needs"] == "test"
    assert flow["permissions"] == {"contents": "read"}          # 只讀:CI 不需要寫入儲存庫的權限
    assert not any("secrets." in str(step) for job in jobs.values() for step in job["steps"])   # 不需要任何金鑰


def test_self_scan_ignores_only_test_material():
    import importlib.util

    spec = importlib.util.spec_from_file_location("self_scan", ROOT / "scripts" / "self_scan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.SKIP == ("tests/", "docs/") and module.BLOCKING == ("critical", "high")
    # 題庫與自我檢查故意放的假金鑰有標明原因,其他地方沒有用 ignore 蓋掉金鑰檢查
    ignored = [p for p in (ROOT / "src").rglob("*.py") if re.search(r"argus: ignore\[SEC00[1-5]\]", p.read_text(encoding="utf-8"))]
    assert {p.name for p in ignored} <= {"corpus.py", "selfcheck.py", "seeded.py", "bandit_adapter.py"}


def _export_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("export_public", ROOT / "scripts" / "export_public.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_export_rules_follow_publicignore():
    module = _export_module()
    rules = module.prefixes()
    assert module.excluded("docs/evolution/STATE.md", rules) and module.excluded("scripts/evolve/measure.py", rules)
    assert module.excluded("docs/screenshots/trust-4-audit.png", rules)
    assert not module.excluded("docs/screenshots/en/overview.png", rules) and not module.excluded("README.md", rules)
    assert not module.excluded("docs/evolutionary.md", rules)          # 前綴要比到資料夾的 /,不是字首相同就算


def test_export_writes_only_public_files(tmp_path):
    import pytest

    if not (ROOT / ".git").exists():
        pytest.skip("公開版的匯出要在開發用的 git 儲存庫裡跑")
    module = _export_module()
    files = module.export(tmp_path)
    assert "README.md" in files and "src/codereview/__init__.py" in files and ".github/workflows/ci.yml" in files
    assert not any(f.startswith(("docs/evolution/", "scripts/evolve/", "docs/trust/")) for f in files)
    assert not (tmp_path / "docs" / "evolution").exists()
    assert module.private_hits(tmp_path) == []


def test_dev_only_tests_are_named_exactly():
    """公開版略過的測試名單要對得上真的測試(改名或刪掉時名單也要跟著改,不然公開版會失敗)。"""
    import conftest

    for node in conftest.DEV_ONLY_TESTS:
        module, _, name = node.partition("::")
        text = (ROOT / "tests" / module).read_text(encoding="utf-8")
        assert f"def {name}(" in text, node
    for module in conftest.DEV_ONLY_MODULES:
        assert (ROOT / "tests" / module).is_file(), module
    if (ROOT / "docs" / "evolution").is_dir():
        assert conftest.DEV_REPO                              # 開發用的儲存庫:這些測試照常跑
    assert len(conftest.DEV_ONLY_TESTS) <= 25                 # 不能拿來把一般的測試藏起來


def test_public_files_do_not_point_to_internal_files():
    """公開的文件、程式、介面不能叫讀者去看公開版沒有的檔案(docs/evolution、docs/trust…)。"""
    internal = [p for p in public_prefixes() if p.endswith("/")]
    problems = []
    for name in public_files():
        path = ROOT / name
        if name.startswith(("tests/", ".github/")) or path.suffix not in (".md", ".py", ".qml", ".yml", ".txt") \
                or name in ("scripts/export_public.py",) or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        problems += [f"{name}: {p}" for p in internal if p in text]
    assert problems == []


def test_export_defaults_to_the_public_author():
    module = _export_module()
    assert module.DEFAULT_AUTHOR == "Chung Chi Cheng <mattchung1110@gmail.com>"


def test_readme_gallery_shows_every_3d_and_2d_view():
    """第 34 代:README 的展示區,每一種 3D 與 2D 圖都有,圖都在、不會太大,公開版也會帶著。"""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    shown = set(re.findall(r"docs/showcase/([\w.-]+)", readme))
    for name in ("network-3d.jpg", "spin.gif", "network-3d-by-category.jpg", "network-3d-by-severity.jpg",
                 "network-3d-selected.jpg", "network-3d-functions.jpg", "architecture-2d.jpg", "risk-matrix.jpg",
                 "treemap.jpg", "dependency-matrix.jpg", "call-chain.jpg", "dataflow-3d.jpg", "dataflow-2d.jpg",
                 "database-3d.jpg", "database-2d.jpg", "scanning.jpg", "splash.jpg"):
        assert name in shown, name
    for name in shown:
        path = ROOT / "docs" / "showcase" / name
        assert path.is_file(), name
        limit = 25_000_000 if name.endswith(".mp4") else 5_000_000 if name.endswith(".gif") else 1_000_000
        assert path.stat().st_size < limit, name
    files = public_files()
    assert "docs/showcase/network-3d.jpg" in files and "tools/make_showcase.py" in files
    assert "docs/showcase/network-3d-zh.jpg" in (ROOT / "README.zh-TW.md").read_text(encoding="utf-8")


def test_release_workflow_publishes_the_installer_and_the_portable_zip():
    import yaml

    flow = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    assert flow[True]["push"]["tags"] == ["v*"] if True in flow else flow["on"]["push"]["tags"] == ["v*"]
    assert flow["permissions"] == {"contents": "read"} and flow["jobs"]["publish"]["permissions"] == {"contents": "write"}
    steps = "\n".join(step.get("run", "") for step in flow["jobs"]["build"]["steps"])
    uploads = "\n".join(str(step.get("with", {}).get("path", "")) for step in flow["jobs"]["build"]["steps"])
    publish = "\n".join(step.get("run", "") for step in flow["jobs"]["publish"]["steps"])
    assert "packaging/build.py" in steps and "Setup.exe" in uploads and "portable.zip" in uploads and "gh release" in publish
    assert "--draft" in publish                               # 新的發行先是草稿,確認過才公開
    build = (ROOT / "packaging" / "build.py").read_text(encoding="utf-8")
    assert "def build_setup" in build and "--onefile" in build and "installer.py" in build
    from codereview import __version__

    notes = (ROOT / "docs" / "releases" / f"v{__version__}.md").read_text(encoding="utf-8")
    assert "SmartScreen" in notes and "仍要執行" in notes and "Setup.exe" in notes
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.index("## Download") < readme.index("## Install from source")
