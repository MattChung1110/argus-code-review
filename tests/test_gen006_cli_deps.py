"""第 6 代第 4–5 輪:補測試(命令列寫出各種格式的報告、pyproject.toml 的套件宣告)。"""
from __future__ import annotations

import json


def test_cli_writes_every_requested_output(store, tmp_path):
    from codereview import cli
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n",
                                 encoding="utf-8")
    (root / "requirements.txt").write_text("requests==2.31.0\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    out = tmp_path / "out" / "report.html"
    paths = {name: tmp_path / "out" / f"r.{name}" for name in ("json", "xlsx", "sbom.json", "sarif")}
    written = cli._write_outputs(store, result.scan_id, root, out, paths["json"], paths["xlsx"], paths["sbom.json"],
                                 paths["sarif"], None)
    assert written == out and "<html" in out.read_text(encoding="utf-8").lower()
    assert all(p.exists() and p.stat().st_size > 0 for p in paths.values())
    assert json.loads(paths["sarif"].read_text(encoding="utf-8"))["version"] == "2.1.0"
    assert json.loads(paths["sbom.json"].read_text(encoding="utf-8"))["bomFormat"] == "CycloneDX"
    only_html = cli._write_outputs(store, result.scan_id, root, tmp_path / "only.html", None, None, None, None, None,
                                   language="en")
    assert only_html.exists() and sorted(p.name for p in tmp_path.glob("only.*")) == ["only.html"]   # 只寫出 HTML


PYPROJECT = '''[project]
name = "demo"
dependencies = ["requests==2.31.0", "Flask[async]>=3"]

[project.optional-dependencies]
docs = ["mkdocs"]

[dependency-groups]
test = ["pytest==8.0", {include-group = "docs"}]

[tool.poetry.dependencies]
python = "^3.12"
Django_Rest = "*"

[tool.poetry.group.dev.dependencies]
black = "*"
'''


def test_pyproject_dependencies_reads_every_style(tmp_path):
    from codereview.analyzers import deep_checks

    project = tmp_path / "pyproject.toml"
    project.write_text(PYPROJECT, encoding="utf-8")
    declared, dev = {}, set()
    assert deep_checks._pyproject_dependencies(project, declared, dev) is True
    assert set(declared) == {"requests", "flask", "mkdocs", "pytest", "django-rest", "black"}
    assert declared["requests"] == ("pyproject.toml", 3, "2.31.0") and declared["pytest"][2] == "8.0"
    assert dev == {"mkdocs", "pytest", "black"} and "python" not in declared


def test_pyproject_without_declarations_or_broken(tmp_path):
    from codereview.analyzers import deep_checks

    project = tmp_path / "pyproject.toml"
    project.write_text("[tool.ruff]\nline-length = 100\n", encoding="utf-8")
    declared, dev = {}, set()
    assert deep_checks._pyproject_dependencies(project, declared, dev) is False and not declared
    project.write_text("[project\nbroken = ", encoding="utf-8")
    assert deep_checks._pyproject_dependencies(project, declared, dev) is False
    project.write_text('[project]\noptional-dependencies = {a = ["x-y.z"]}\n', encoding="utf-8")
    assert deep_checks._pyproject_dependencies(project, declared, dev) is True and dev == {"x-y-z"}


def test_declared_dependencies_merges_requirement_files_and_pyproject(tmp_path):
    from codereview.analyzers import deep_checks

    assert deep_checks.declared_dependencies(tmp_path) == ({}, set(), False)
    (tmp_path / "requirements.txt").write_text(
        "# 註解\nrequests==2.31.0  # 主程式\n-r other.txt\ngit+https://x/y.git\nnumpy[extra]\n", encoding="utf-8")
    (tmp_path / "requirements-dev.txt").write_text("pytest==8.0\nrequests==9.9\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    declared, dev, found = deep_checks.declared_dependencies(tmp_path)
    assert found is True
    assert declared["requests"] == ("requirements.txt", 2, "2.31.0")          # 先看到的那一個為準
    assert declared["numpy"] == ("requirements.txt", 5, "")
    assert declared["pytest"][0] == "requirements-dev.txt" and {"pytest", "black"} <= dev
    assert "requests" in dev                                                   # 開發檔案也列了一次
    assert not any(key.startswith(("-", "git")) for key in declared)


def test_query_hardening_plain_english_and_punctuation():
    from codereview.desktop.query import parse

    assert parse("method not allowed")["symbol"] == "" and parse("method not allowed")["text"] == "method not allowed"
    assert parse("function getUser")["symbol"] == "getUser" and parse("def run()")["symbol"] == "run"
    assert parse("高 app/db.py, 函式 get_user,") == {"severity": "high", "status": "", "category": "", "file": "app/db.py",
                                                    "symbol": "get_user", "text": ""}
    assert parse("/")["file"] == "" and parse("函式")["text"] == "函式"
