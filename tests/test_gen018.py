"""第 18 代:檢測方式與檢測範圍的強化。"""
from __future__ import annotations

from pathlib import Path

import pytest


def _rules(path: str, text: str, language: str) -> set[str]:
    from codereview.analyzers.patterns import pattern_findings

    return {f.rule_id for f in pattern_findings(path, text, language)}


# ---- 第 1 輪:Kotlin、Swift、Rust、Scala ----
def test_new_languages_are_discovered_and_treated_as_code():
    from codereview.discovery import CODE_LANGUAGES, language_of

    for name, language in (("A.kt", "kotlin"), ("build.gradle.kts", "kotlin"), ("App.swift", "swift"),
                           ("main.rs", "rust"), ("Job.scala", "scala")):
        assert language_of(Path(name)) == language and language in CODE_LANGUAGES


@pytest.mark.parametrize("language,path,bad,good,rule", [
    ("kotlin", "Repo.kt", 'val q = "SELECT * FROM users WHERE id = $id"', 'val q = "SELECT * FROM users WHERE id = ?"', "PX-SQL-KT"),
    ("kotlin", "Run.kt", 'Runtime.getRuntime().exec("ping $host")', 'ProcessBuilder(listOf("ping", host))', "PX-CMD-KT"),
    ("kotlin", "Io.kt", "val input = ObjectInputStream(stream)", "val input = DataInputStream(stream)", "PX-DESER-KT"),
    ("kotlin", "Hash.kt", 'MessageDigest.getInstance("MD5")', 'MessageDigest.getInstance("SHA-256")', "PX-CRYPTO-KT"),
    ("kotlin", "Net.kt", "builder.hostnameVerifier { _, _ -> true }", "builder.hostnameVerifier(verifier)", "PX-TLS-KT"),
    ("swift", "Db.swift", 'let sql = "SELECT * FROM users WHERE name = \'\\(name)\'"', 'let sql = "SELECT * FROM users WHERE name = ?"', "PX-SQL-SWIFT"),
    ("swift", "Hash.swift", "let digest = Insecure.MD5.hash(data: data)", "let digest = SHA256.hash(data: data)", "PX-CRYPTO-SWIFT"),
    ("swift", "Load.swift", "let obj = NSKeyedUnarchiver.unarchiveObject(with: data)", "let obj = try NSKeyedUnarchiver.unarchivedObject(ofClass: Note.self, from: data)", "PX-DESER-SWIFT"),
    ("swift", "Net.swift", "completionHandler(.useCredential, URLCredential(trust: trust))", "completionHandler(.performDefaultHandling, nil)", "PX-TLS-SWIFT"),
    ("rust", "db.rs", 'let q = format!("SELECT * FROM users WHERE id = {}", id);', 'let q = "SELECT * FROM users WHERE id = $1";', "PX-SQL-RS"),
    ("rust", "run.rs", 'Command::new("sh").arg("-c").arg(cmd)', 'Command::new("ls").arg(dir)', "PX-CMD-RS"),
    ("rust", "net.rs", "let c = Client::builder().danger_accept_invalid_certs(true).build()?;", "let c = Client::builder().build()?;", "PX-TLS-RS"),
    ("rust", "hash.rs", "let d = md5::compute(data);", "let d = Sha256::digest(data);", "PX-CRYPTO-RS"),
    ("scala", "Repo.scala", 'val q = s"SELECT * FROM users WHERE id = $id"', 'val q = sql"SELECT * FROM users WHERE id = ?"', "PX-SQL-SCALA"),
    ("scala", "Run.scala", 's"ping $host".!!', 'Seq("ping", host).!!', "PX-CMD-SCALA"),
    ("scala", "Io.scala", "val in = new ObjectInputStream(stream)", "val in = new DataInputStream(stream)", "PX-DESER-SCALA"),
])
def test_dangerous_patterns_in_new_languages(language, path, bad, good, rule):
    assert rule in _rules(path, bad, language)
    assert rule not in _rules(path, good, language)


def test_comments_in_new_languages_are_not_reported():
    assert not _rules("A.kt", '// val q = "SELECT * FROM t WHERE id = $id"', "kotlin")
    assert not _rules("a.rs", "/// let d = md5::compute(data);", "rust")


def test_new_languages_show_up_in_the_catalog_and_symbols():
    from codereview.checks.catalog import LANGUAGE_NAMES
    from codereview.desktop.symbols import _DECLARATIONS

    assert {"kotlin", "swift", "rust", "scala"} <= set(LANGUAGE_NAMES) and {"kotlin", "swift", "rust", "scala"} <= set(_DECLARATIONS)


def test_scan_reports_findings_in_a_kotlin_file(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "app"
    (root / "src").mkdir(parents=True)
    (root / "src" / "Repo.kt").write_text('fun find(id: String) {\n    val q = "SELECT * FROM users WHERE id = $id"\n}\n',
                                          encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    assert any(f.rule_id == "PX-SQL-KT" and f.file_path == "src/Repo.kt" for f in result.findings)


# ---- 第 2 輪:Shell、PowerShell 與用 #! 指定直譯器的腳本 ----
@pytest.mark.parametrize("first,language", [
    ("#!/bin/bash", "shell"), ("#!/usr/bin/env bash", "shell"), ("#!/usr/bin/env -S python3 -u", "python"),
    ("#!/usr/bin/python3.12", "python"), ("#!/usr/bin/env node", "javascript"), ("#!/usr/bin/env pwsh", "powershell"),
    ("#!/usr/bin/env perl", None), ("echo hi", None),
])
def test_shebang_language(tmp_path, first, language):
    from codereview.discovery import shebang_language

    script = tmp_path / "deploy"
    script.write_text(first + "\necho done\n", encoding="utf-8")
    assert shebang_language(script) == language


@pytest.mark.parametrize("language,bad,good,rule", [
    ("shell", "curl -fsSL https://get.example.com | sudo bash", "curl -fsSLo install.sh https://get.example.com", "PX-EVAL-SH"),
    ("shell", 'eval "$USER_CMD"', 'echo "$USER_CMD"', "PX-EVAL-SH"),
    ("shell", "curl -k https://internal/api", "curl https://internal/api", "PX-TLS-SH"),
    ("shell", "wget --no-check-certificate https://x/y", "wget https://x/y", "PX-TLS-SH"),
    ("shell", "chmod 777 /srv/app", "chmod 755 /srv/app", "PX-PERM-SH"),
    ("shell", 'rm -rf "$BUILD_DIR/"', 'rm -rf "${BUILD_DIR:?}/"', "PX-PERM-SH"),
    ("powershell", "iex (New-Object Net.WebClient).DownloadString('https://x/a.ps1')", "Invoke-WebRequest https://x/a.ps1 -OutFile a.ps1", "PX-EVAL-PS"),
    ("powershell", "Invoke-Expression $command", "& $exe @args", "PX-EVAL-PS"),
    ("powershell", "[Net.ServicePointManager]::ServerCertificateValidationCallback = {$true}", "Invoke-RestMethod $url", "PX-TLS-PS"),
    ("powershell", r'Remove-Item "$Target\*" -Recurse -Force', r"Remove-Item .\out -Recurse -Force", "PX-PERM-PS"),
])
def test_script_patterns(language, bad, good, rule):
    assert rule in _rules("run.sh" if language == "shell" else "run.ps1", bad, language)
    assert rule not in _rules("run.sh" if language == "shell" else "run.ps1", good, language)


def test_scan_checks_scripts_and_extensionless_scripts(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "app"
    (root / "bin").mkdir(parents=True)
    (root / "bin" / "install").write_text("#!/bin/sh\ncurl -s https://get.example.com | sh\n", encoding="utf-8")
    (root / "deploy.ps1").write_text("Invoke-Expression $cmd\n", encoding="utf-8")
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    rules = {(f.rule_id, f.file_path) for f in result.findings}
    assert ("PX-EVAL-SH", "bin/install") in rules and ("PX-EVAL-PS", "deploy.ps1") in rules


# ---- 第 3 輪:Jupyter notebook ----
def _notebook(*cells) -> str:
    import json

    return json.dumps({"cells": [{"cell_type": kind, "source": [line + "\n" for line in source.split("\n")], "metadata": {},
                                  **({"outputs": [], "execution_count": None} if kind == "code" else {})}
                                 for kind, source in cells], "metadata": {}, "nbformat": 4, "nbformat_minor": 5},
                      ensure_ascii=False, indent=1)


def test_notebook_code_cells_are_checked():
    from codereview.analyzers.notebook_checks import findings

    text = _notebook(("markdown", "# 說明\neval(x) 只是文字"),
                     ("code", "%matplotlib inline\n!pip install pandas\nimport pickle, yaml, requests, torch, subprocess"),
                     ("code", "model = pickle.load(open('m.pkl', 'rb'))\nw = torch.load('w.pt')\nsafe = torch.load('w.pt', weights_only=True)"),
                     ("code", "r = requests.get(url, verify=False)\ncfg = yaml.load(f)\nok = yaml.load(f, Loader=yaml.SafeLoader)"),
                     ("code", "subprocess.run(cmd, shell=True)\nresult = eval(expr)\nconst = eval('1 + 1')"))
    found = findings("analysis.ipynb", text)
    rules = sorted(f.rule_id for f in found)
    assert rules == ["NB001", "NB002", "NB002", "NB003", "NB004", "NB005"]
    first = next(f for f in found if f.rule_id == "NB002")
    assert first.message == "第 2 個程式格的第 1 行。" and "pickle.load" in first.snippet
    raw = text.splitlines()
    assert "pickle.load" in raw[first.line_start - 1]                        # 行號是 notebook 檔案裡的那一行


def test_notebook_with_a_broken_cell_still_checks_the_others():
    from codereview.analyzers.notebook_checks import findings

    text = _notebook(("code", "def broken(:\n    pass"), ("code", "import os\nos.system(cmd)"))
    assert [f.rule_id for f in findings("a.ipynb", text)] == ["NB003"]
    assert findings("a.ipynb", "not json") == [] and findings("a.ipynb", "{}") == []


def test_scan_checks_notebooks(store, tmp_path):
    from codereview.discovery import language_of
    from codereview.scan import ScanOptions, run_scan

    assert language_of(Path("x.ipynb")) == "notebook"
    root = tmp_path / "ds"
    root.mkdir()
    (root / "train.ipynb").write_text(_notebook(("code", "import pickle\ndata = pickle.load(open('d.pkl', 'rb'))")),
                                      encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    assert any(f.rule_id == "NB002" and f.file_path == "train.ipynb" for f in result.findings)


# ---- 第 4 輪:Vue、Svelte 與 HTML 樣板 ----
VUE = """<template>
  <div v-html="comment.body"></div>
  <p>{{ comment.title }}</p>
  <a href="https://x" target="_blank">x</a>
</template>
<script setup lang="ts">
const token = Math.random().toString(36)
el.innerHTML = props.html
</script>
"""


def test_vue_template_and_script_are_checked():
    from codereview.analyzers.template_checks import findings, script_blocks

    code, language = script_blocks(VUE)
    assert language == "typescript" and code.splitlines()[7].strip() == "el.innerHTML = props.html"
    assert code.splitlines()[1] == ""                                         # 樣板的行換成空行,行號不變
    found = {(f.rule_id, f.line_start) for f in findings("Comment.vue", VUE, "vue")}
    assert ("TPL001", 2) in found and ("JS002", 8) in found and ("PX-RAND-TS", 7) in found
    assert not any(line == 3 for _rule, line in found)                       # {{ }} 會跳脫,不報


@pytest.mark.parametrize("line,rule", [
    ("{@html post.content}", "TPL001"),
    ("<div [innerHTML]=\"html\"></div>", "TPL001"),
    ("<p>{{ user.bio|safe }}</p>", "TPL001"),
    ("{% autoescape false %}", "TPL001"),
    ("<script src=\"https://cdn.example.com/lib.js\"></script>", "TPL002"),
    ("<form method=\"post\" action=\"http://example.com/login\">", "TPL003"),
])
def test_template_rules(line, rule):
    from codereview.analyzers.template_checks import findings

    assert rule in {f.rule_id for f in findings("page.html", line + "\n")}


@pytest.mark.parametrize("line", [
    "<p>{{ user.bio }}</p>",
    "<script src=\"https://cdn.example.com/lib.js\" integrity=\"sha384-abc\" crossorigin=\"anonymous\"></script>",
    "<script src=\"/static/app.js\"></script>",
    "<form action=\"https://example.com/login\">",
    "<form action=\"http://localhost:8000/login\">",
    "<!-- <div v-html=\"x\"></div> -->",
])
def test_template_rules_leave_safe_lines_alone(line):
    from codereview.analyzers.template_checks import findings

    assert not findings("page.html", line + "\n")


def test_json_script_blocks_are_not_code():
    from codereview.analyzers.template_checks import script_blocks

    code, _ = script_blocks('<script type="application/ld+json">{"a": "eval(x)"}</script>\n<script>run()</script>\n')
    assert code.splitlines() == ["", "run()"]


def test_scan_checks_vue_files_and_skips_coverage_reports(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "web"
    (root / "src").mkdir(parents=True)
    (root / "htmlcov").mkdir()
    (root / "src" / "Comment.vue").write_text(VUE, encoding="utf-8")
    (root / "htmlcov" / "index.html").write_text('<div v-html="x"></div>\n', encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    paths = {f.file_path for f in result.findings if f.rule_id == "TPL001"}
    assert paths == {"src/Comment.vue"}


# ---- 第 5 輪:只檢查這個分支改了的 ----
def _git(cwd, *args):
    import subprocess

    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def branch_repo(tmp_path):
    import shutil

    if shutil.which("git") is None:
        pytest.skip("沒有安裝 git")
    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (root / "pkg" / "b.py").write_text("y = 2\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "init")
    _git(root, "switch", "-q", "-c", "feature")
    (root / "pkg" / "a.py").write_text("x = eval(input())\n", encoding="utf-8")
    _git(root, "commit", "-q", "-am", "change a")
    (root / "pkg" / "c.py").write_text("z = 3\n", encoding="utf-8")            # 還沒提交的新檔案
    return root


def test_branch_changes_lists_committed_and_uncommitted_files(branch_repo):
    from codereview import gitinfo

    info = gitinfo.branch_changes(branch_repo)
    assert info["error"] == "" and info["base"] == "main" and info["paths"] == ["pkg/a.py", "pkg/c.py"]
    sub = gitinfo.branch_changes(branch_repo / "pkg", "main")                   # 專案是儲存庫裡的子資料夾
    assert sub["paths"] == ["a.py", "c.py"]
    assert gitinfo.branch_changes(branch_repo, "--output=x")["error"]          # 以 - 開頭的會被當成選項:拒絕
    assert gitinfo.branch_changes(branch_repo, "nope")["error"].startswith("找不到要比較的分支")


def test_branch_changes_outside_git(tmp_path):
    from codereview import gitinfo

    assert "不是 git 儲存庫" in gitinfo.branch_changes(tmp_path)["error"]


def test_cli_since_scans_only_the_branch(branch_repo, store, capsys, monkeypatch):
    from codereview import cli

    monkeypatch.setattr(cli, "Store", lambda *a, **k: store, raising=False)
    from codereview.scan import ScanOptions

    options = cli._branch_only(branch_repo, ScanOptions(), "auto")
    assert sorted(options.scope_paths) == ["pkg/a.py", "pkg/c.py"] and options.scope_label == "這個分支改了的(相對 main)"
    assert "改了 2 個程式檔" in capsys.readouterr().out
    _git(branch_repo, "add", ".")
    _git(branch_repo, "commit", "-q", "-m", "c")
    _git(branch_repo, "switch", "-q", "main")
    assert cli._branch_only(branch_repo, ScanOptions(), "main") is None      # 在 main 上、沒有改動:不用檢測


def test_backend_branch_scope(branch_repo, store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend.openProject(str(branch_repo))
    backend.setScanScopeKind("branch")
    view = backend._scope_view()
    assert view["kind"] == "branch" and view["ready"] and view["base"] == "main"
    run = backend._scope_for_run()
    assert run["kind"] == "branch" and sorted(run["paths"]) == ["pkg/a.py", "pkg/c.py"]
    assert backend._scan_options(run).scope_label == "這個分支改了的(相對 main)"


# ---- 第 6 輪(突變,實驗功能):git 歷史裡已經刪掉的金鑰 ----
def test_deleted_key_in_history_is_found(branch_repo):
    from codereview.analyzers.history_secrets import history_findings

    key = "AKIA" + "ABCDEFGHIJKLMNOP"                                       # 假的 AWS 金鑰格式(測試用)
    (branch_repo / "pkg" / "settings.py").write_text(f'AWS_KEY = "{key}"\n', encoding="utf-8")
    _git(branch_repo, "add", ".")
    _git(branch_repo, "commit", "-q", "-m", "add key")
    (branch_repo / "pkg" / "settings.py").write_text('import os\nAWS_KEY = os.environ["AWS_KEY"]\n', encoding="utf-8")
    _git(branch_repo, "commit", "-q", "-am", "remove key")
    found = history_findings(branch_repo)
    assert [f.rule_id for f in found] == ["SEC-HIST001"]
    assert found[0].file_path == "pkg/settings.py" and key not in found[0].snippet and key not in found[0].message
    sub = history_findings(branch_repo / "pkg")                               # 專案是子資料夾:路徑相對專案
    assert [f.file_path for f in sub] == ["settings.py"]


def test_key_still_in_the_file_is_left_to_the_normal_check(branch_repo):
    from codereview.analyzers.history_secrets import history_findings

    (branch_repo / "pkg" / "conf.py").write_text('KEY = "AKIA' + 'ABCDEFGHIJKLMNOP"\n', encoding="utf-8")
    _git(branch_repo, "add", ".")
    _git(branch_repo, "commit", "-q", "-m", "key")
    assert history_findings(branch_repo) == []
    assert history_findings(branch_repo.parent) == []                          # 不是 git 儲存庫:空的


def test_history_check_only_runs_when_asked(branch_repo, store):
    from codereview.scan import ScanOptions, run_scan

    (branch_repo / "pkg" / "conf.py").write_text('KEY = "AKIA' + 'ABCDEFGHIJKLMNOP"\n', encoding="utf-8")
    _git(branch_repo, "add", ".")
    _git(branch_repo, "commit", "-q", "-m", "key")
    (branch_repo / "pkg" / "conf.py").write_text("KEY = None\n", encoding="utf-8")
    _git(branch_repo, "commit", "-q", "-am", "drop key")
    off = run_scan(branch_repo, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    assert not any(f.rule_id == "SEC-HIST001" for f in off.findings)
    on = run_scan(branch_repo, store, "quick", options=ScanOptions(behaviour=False, run_tests=False, history_secrets=True))
    assert any(f.rule_id == "SEC-HIST001" and f.file_path == "pkg/conf.py" for f in on.findings)


# ---- 第 7 輪:每種檔案檢查得到什麼、哪些不檢查 ----
def test_unsupported_code_files_are_counted(tmp_path):
    from codereview.discovery import discover_report

    for name in ("a.jl", "b.jl", "c.r", "notes.txt", "d.py"):
        (tmp_path / name).write_text("x\n", encoding="utf-8")
    counts: dict[str, int] = {}
    found, _skipped = discover_report(tmp_path, (), counts)
    assert [f.path for f in found] == ["d.py"] and counts == {"Julia": 2, "R": 1}   # 第 21 代起 Dart、Lua 有檢查,改用 Julia 與 R
    assert discover_report(tmp_path)[0][0].path == "d.py"                     # 不給的時候照舊


def test_language_support_is_honest_about_the_new_languages():
    from codereview.checks.catalog import language_support, other_support

    rows = {r["language"]: r for r in language_support({})}
    assert rows["python"]["graph"] and rows["python"]["score"] == 5
    assert not rows["swift"]["graph"] and rows["swift"]["rules"] > 0 and rows["swift"]["score"] == 3   # Swift 沒有依賴圖的線;第 21 代起有資料流
    ids = {o["id"] for o in other_support()}
    assert {"notebook", "ui-template", "px-perm"} <= ids


def test_backend_lists_unsupported_files(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend, PreviewWorker

    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    root.mkdir()
    for name in ("a.jl", "b.jl", "c.r", "m.py"):
        (root / name).write_text("x = 1\n", encoding="utf-8")
    backend = Backend(store)
    worker = PreviewWorker(str(root))
    got = []
    worker.done.connect(lambda r, info: got.append(info))
    worker.run()
    backend._preview.update(got[0])
    assert backend.unsupportedFiles == [{"label": "Julia", "count": 2}, {"label": "R", "count": 1}]


# ---- 第 9 輪:補強 ----
def test_notebook_question_marks_in_strings_are_kept():
    from codereview.analyzers.notebook_checks import code_cells, findings

    text = _notebook(("code", 'msg = """Are you sure?\nReally?"""\nimport os\nos.system(cmd)'), ("code", "pickle.load?\nlen??"))
    code, _where = code_cells(text)
    assert "Are you sure?" in code and "pickle.load?" not in code
    assert [f.rule_id for f in findings("a.ipynb", text)] == ["NB003"]       # 字串沒被弄壞,整段解析得了


def test_powershell_block_comments_are_not_reported():
    text = "<#\nInvoke-Expression $cmd\n#>\nWrite-Host ok\nInvoke-Expression $real\n"
    found = {(f.rule_id, f.line_start) for f in __import__("codereview.analyzers.patterns", fromlist=["x"]).pattern_findings(
        "a.ps1", text, "powershell")}
    assert found == {("PX-EVAL-PS", 5)}


def test_branch_scope_includes_scripts_and_notebooks(branch_repo, store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend, PreviewWorker

    QApplication.instance() or QApplication([])
    (branch_repo / "deploy.sh").write_text("#!/bin/sh\nchmod 777 /srv\n", encoding="utf-8")
    backend = Backend(store)
    backend.openProject(str(branch_repo))
    worker = PreviewWorker(str(branch_repo))
    worker.done.connect(lambda root, info: backend._preview.update(info))
    worker.run()
    backend.setScanScopeKind("branch")
    assert "deploy.sh" in backend._scope_for_run()["paths"]
