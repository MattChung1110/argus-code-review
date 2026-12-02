"""第 26 代:沒有實驗功能。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_experiment_switch_or_gate_anywhere():
    for path in [*(ROOT / "ui").rglob("*.qml"), *(ROOT / "src").rglob("*.py")]:
        text = path.read_text(encoding="utf-8", errors="replace")
        assert "Backend.experiments" not in text and "self.experiments" not in text, path
        assert "setExperiments" not in text, path


def test_no_experiment_wording_in_the_product():
    """畫面、規則說明、檢測方法、翻譯都不再說「實驗」(開發紀錄 docs/evolution 不算)。"""
    for path in [*(ROOT / "ui" / "CodeReviewContent").rglob("*.qml"), *(ROOT / "src").rglob("*.py"),
                 ROOT / "src/codereview/knowledge/methods.json"]:
        assert "實驗" not in path.read_text(encoding="utf-8", errors="replace"), path
    english = json.loads((ROOT / "ui/i18n/en.json").read_text(encoding="utf-8"))
    assert not [k for k in english if "實驗" in k]
    assert not [v for v in english.values() if "Experiment" in v]


def test_old_settings_file_with_experiments_still_loads(tmp_path):
    from codereview.desktop.settings import Settings

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"experiments": "1", "language": "en"}), encoding="utf-8")
    settings = Settings(path)
    assert "experiments" not in settings.values


def test_filter_by_person_matches_owner_and_recent_author():
    """能力地圖 L2:依人篩選比對 CODEOWNERS 的負責人與檔案的最近修改者。"""
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.findings_model import FindingsModel

    QApplication.instance() or QApplication([])
    findings = []
    for i, path in enumerate(("a.py", "b.py", "c.py")):
        findings.append({"fingerprint": f"f{i}", "rule_id": "R", "source": "bandit", "category": "security",
                         "severity": "high", "title": "t", "message": "m", "file_path": path, "line_start": 1,
                         "line_end": 1, "snippet": "", "verified": True, "mark": "", "suggestion": "", "risk": "", "cwe": ""})
    model = FindingsModel()
    model.set_findings(findings, authors={"a.py": "Ann", "b.py": "Bob"}, owners={"c.py": "@ann-team @ops"})
    assert [o["value"] for o in model.authors()] == ["", "@ann-team", "@ops", "Ann", "Bob"]
    model.set_filter("", "", author="Ann")
    assert [r["filePath"] for r in model.rows()] == ["a.py"]
    model.set_filter("", "", author="@ops")
    assert [r["filePath"] for r in model.rows()] == ["c.py"]
    model.set_filter("", "", author="")
    assert len(model.rows()) == 3


def test_detail_offers_filter_by_the_blamed_person():
    page = (ROOT / "ui/CodeReviewContent/FindingDetail.qml").read_text(encoding="utf-8")
    start = page.index('objectName: "filterByBlameAuthor"')
    block = page[start:start + 900]
    assert "Backend.authorOptions.some" in block and "Backend.setFilter(" in block and "glyph:" in block
    caps = (ROOT / "docs/evolution/CAPABILITIES.md").read_text(encoding="utf-8")
    assert "| L2 | 每個問題最後是誰改的(git blame),可以依人篩選 | 問題 | P2 | 已驗收 |" in caps


def test_rule_ids_do_not_collide_between_ci_workflow_and_pipeline_checks():
    """第 26 代:CI 設定檔的規則(infra_checks)原本用 CI001–CI004,和 ci_checks 的 CI001–CI003 撞號。"""
    from codereview.analyzers import infra_checks
    from codereview.checks.catalog import CATALOG
    from codereview.scan import PROJECT_WIDE_RULES
    from codereview.trust.tiers import FACT_RULES

    source = Path(infra_checks.__file__).read_text(encoding="utf-8")
    assert '"CI00' not in source and '"CIW001"' in source
    for rule in ("CIW001", "CIW002", "CIW003", "CIW004"):
        assert not rule.startswith(PROJECT_WIDE_RULES) and not rule.startswith(FACT_RULES), rule
        assert [c.id for c in CATALOG if any(rule.startswith(r) for r in c.rules)] == ["cfg-ci"], rule
    assert [c.id for c in CATALOG if any("CI001".startswith(r) for r in c.rules)] == ["ci-config"]


def _cred_project(tmp_path):
    root = tmp_path / "proj"
    (root / "deploy").mkdir(parents=True)
    (root / "tests" / "fixtures").mkdir(parents=True)
    (root / ".docker").mkdir()
    (root / "node_modules" / "pkg").mkdir(parents=True)
    pem = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIEow\n-----END RSA " + "PRIVATE KEY-----\n"
    (root / "deploy" / "server.pem").write_text(pem, encoding="utf-8")
    (root / "deploy" / "cert.pem").write_text("-----BEGIN CERTIFICATE-----\nMIIB\n", encoding="utf-8")   # 憑證不是私鑰
    (root / "tests" / "fixtures" / "id_rsa").write_text(pem, encoding="utf-8")
    (root / ".npmrc").write_text("registry=https://r\n//registry.npmjs.org/:_authToken=npm_" + "a1b2c3d4e5f6\n",
                                 encoding="utf-8")
    (root / "deploy" / ".npmrc").write_text("//registry.npmjs.org/:_authToken=${NPM_TOKEN}\n", encoding="utf-8")
    (root / ".pypirc").write_text("[pypi]\nusername = __token__\npassword = pypi-" + "AgEIcHlwaS5vcmc\n", encoding="utf-8")
    (root / ".git-credentials").write_text("https://me:" + "ghp_secret123@github.com\n", encoding="utf-8")
    (root / ".docker" / "config.json").write_text('{"auths": {"r.io": {"auth": "dXNlcjpwYXNzd29yZA=="}}}', encoding="utf-8")
    (root / "deploy" / "kubeconfig.yaml").write_text("users:\n- name: a\n  user:\n    token: eyJhbGciOi" + "Jsecret\n",
                                                     encoding="utf-8")
    (root / "deploy" / "store.p12").write_bytes(b"\x30\x82")
    (root / ".htpasswd").write_text("admin:$apr1$" + "abc$def\n", encoding="utf-8")
    (root / "node_modules" / "pkg" / "key.pem").write_text(pem, encoding="utf-8")
    return root


def test_credential_files_are_found_and_masked(tmp_path):
    from codereview.analyzers import credential_files

    root = _cred_project(tmp_path)
    found = credential_files.findings(root, runner=lambda cmd, cwd: "")
    got = sorted((f.file_path, f.rule_id, f.severity.value) for f in found)
    assert got == sorted([
        ("deploy/server.pem", "CRED001", "high"), ("tests/fixtures/id_rsa", "CRED001", "low"),
        (".npmrc", "CRED002", "high"), (".pypirc", "CRED002", "high"), (".git-credentials", "CRED002", "high"),
        (".docker/config.json", "CRED002", "high"), ("deploy/kubeconfig.yaml", "CRED002", "high"),
        ("deploy/store.p12", "CRED001", "high"), (".htpasswd", "CRED003", "medium")])
    text = " ".join(f.message + f.snippet for f in found)
    for secret in ("a1b2c3d4e5f6", "AgEIcHlwaS5vcmc", "ghp_secret123", "dXNlcjpwYXNzd29yZA", "Jsecret"):
        assert secret not in text, secret
    npm = next(f for f in found if f.file_path == ".npmrc")
    assert npm.line_start == 2


def test_credential_files_skip_git_ignored(tmp_path):
    from codereview.analyzers import credential_files

    root = _cred_project(tmp_path)
    seen = []

    def runner(cmd, cwd):
        seen.append(cmd)
        return ".npmrc\n.docker/config.json\n"

    found = credential_files.findings(root, runner=runner)
    assert ".npmrc" not in {f.file_path for f in found} and ".docker/config.json" not in {f.file_path for f in found}
    assert "check-ignore" in seen[0] and "--no-index" not in seen[0]        # 已經提交的檔案不算忽略


def test_credential_files_run_in_a_full_scan(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = _cred_project(tmp_path)
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    rules = {f.rule_id for f in result.findings}
    assert {"CRED001", "CRED002", "CRED003"} <= rules


ROUTE = """import { findUser, safeFind as lookup } from "../db/users";
const { run } = require("./exec");

app.get("/u", (req, res) => {
  const name = req.query.name;
  findUser(name);
  lookup(req.query.id);
  run(req.body.cmd);
  findUser("literal");
});
"""
USERS = """export function findUser(name) {
  return db.query("SELECT * FROM users WHERE name = '" + name + "'");
}
export function safeFind(id) {
  return db.query("SELECT * FROM users WHERE id = ?", [id]);
}
"""
EXEC = """function run(cmd) {
  return child_process.exec("ls " + cmd);
}
module.exports = { run };
"""


def test_cross_file_flow_through_named_imports():
    from codereview.dataflow import taint_cross

    files = [("routes/users.js", ROUTE, "javascript"), ("db/users.ts", USERS, "typescript"),
             ("routes/exec.js", EXEC, "javascript")]
    found = taint_cross.findings(files)
    got = sorted((f.file_path, f.line_start, f.rule_id) for f in found)
    assert got == [("routes/users.js", 6, "TAINT-SQL"), ("routes/users.js", 8, "TAINT-CMD")]
    sql = next(f for f in found if f.rule_id == "TAINT-SQL")
    assert "db/users.ts" in sql.message and "findUser" in sql.message and "第 2 行" in sql.message
    assert sql.source == "taint-lite"


def test_cross_file_summary_marks_only_unsafe_params():
    from codereview.dataflow import taint_cross

    summary = taint_cross.summary("db/users.ts", USERS, "typescript")
    assert set(summary) == {"findUser"} and summary["findUser"]["name"][1] == "TAINT-SQL"
    assert taint_cross._imports(ROUTE) == [("findUser", "findUser", "../db/users"), ("lookup", "safeFind", "../db/users"),
                                          ("run", "run", "./exec")]


def test_cross_file_flow_in_a_scan(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "web"
    (root / "routes").mkdir(parents=True)
    (root / "db").mkdir()
    (root / "routes" / "users.js").write_text(ROUTE, encoding="utf-8")
    (root / "routes" / "exec.js").write_text(EXEC, encoding="utf-8")
    (root / "db" / "users.ts").write_text(USERS, encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    crossing = [f for f in result.findings if f.file_path == "routes/users.js" and f.rule_id in ("TAINT-SQL", "TAINT-CMD")]
    assert {f.line_start for f in crossing} >= {6, 8}


def test_child_process_exec_is_a_command_not_sql():
    from codereview.dataflow import taint_lite

    for call in ("child_process.exec", "cp.exec", "shell.exec"):
        code = f'function f(req) {{ {call}("ls " + req.query.a) }}'
        assert [x.rule_id for x in taint_lite.findings("x.js", code, "javascript")] == ["TAINT-CMD"], call
    sql = 'function f(req) { db.exec("DELETE FROM t WHERE id=" + req.query.a) }'
    assert [x.rule_id for x in taint_lite.findings("x.js", sql, "javascript")] == ["TAINT-SQL"]


def test_rule_ids_are_produced_by_one_module_only():
    """第 26 代第 5 輪撞號的教訓:同一個規則代號只能由一個檢查模組產生(Python 與 JavaScript 版的 GUARD001 是同一條規則)。"""
    import re

    allowed = {"GUARD001": {"own_guards.py", "own_guards_js.py"}, "JS002": {"extra_checks.py", "own_guards_js.py"}}
    ids: dict[str, set[str]] = {}
    pattern = re.compile(r'"((?!CWE)[A-Z][A-Z]{1,7}(?:-[A-Z]+)*-?\d{3})"')
    for folder in ("analyzers", "dataflow"):
        for path in (ROOT / "src/codereview" / folder).glob("*.py"):
            for match in pattern.finditer(path.read_text(encoding="utf-8")):
                ids.setdefault(match.group(1), set()).add(path.name)
    clashes = {rule: names for rule, names in ids.items() if len(names) > 1 and names != allowed.get(rule)}
    assert not clashes, clashes
    assert "CRED001" in ids and "CIW001" in ids


def test_cross_file_handles_cycles_missing_targets_and_reexports():
    from codereview.dataflow import taint_cross

    a = 'import { b } from "./b";\nexport function a(x) { return b(x); }\nb(req.query.q);\n'
    b = 'import { a } from "./a";\nexport function b(y) { return db.query("SELECT " + y); }\na(req.query.z);\n'
    found = taint_cross.findings([("a.js", a, "javascript"), ("b.js", b, "javascript")])
    assert ("a.js", 3) in {(f.file_path, f.line_start) for f in found}            # 互相匯入:不會一直繞
    lonely = 'import { gone } from "./missing";\ngone(req.query.q);\n'
    outside = 'import { x } from "../../../etc/thing";\nx(req.query.q);\n'
    assert taint_cross.findings([("r.js", lonely, "javascript"), ("s.js", outside, "javascript")]) == []
    python = taint_cross.findings([("r.py", "from .db import f\nf(request.args['q'])\n", "python")])
    assert python == []                                                           # 只看 JavaScript / TypeScript


def test_cross_file_skips_sanitized_arguments():
    from codereview.dataflow import taint_cross

    route = 'import { findUser } from "./db";\nfindUser(parseInt(req.query.id));\nfindUser(escapeHtml(req.query.n));\n'
    db = 'export function findUser(v) {\n  return db.query("SELECT * FROM u WHERE id = " + v);\n}\n'
    assert taint_cross.findings([("route.js", route, "javascript"), ("db.js", db, "javascript")]) == []


def test_credential_files_ignore_example_npmrc_and_public_keys(tmp_path):
    from codereview.analyzers import credential_files

    (tmp_path / ".npmrc").write_text("registry=https://registry.npmjs.org/\nsave-exact=true\n", encoding="utf-8")
    (tmp_path / "id_rsa.pub").write_text("ssh-rsa AAAAB3Nza me@host\n", encoding="utf-8")
    (tmp_path / "license.key").write_text("ABCD-EFGH-IJKL\n", encoding="utf-8")
    (tmp_path / ".pypirc").write_text("[pypi]\nusername = __token__\npassword = ${PYPI_TOKEN}\n", encoding="utf-8")
    assert credential_files.findings(tmp_path, runner=lambda cmd, cwd: "") == []


def test_ssrf_only_counts_the_url_argument_in_javascript():
    """第 26 代第 9 輪:在大專案上試跨檔案資料流,5 個都是外部輸入放在 fetch 的 body 裡(送出去的資料,不是網址)。"""
    from codereview.dataflow import taint_cross, taint_lite

    body = "function f(req) {\n  return fetch(BASE + '/rpc', {method: 'POST', body: JSON.stringify({x: req.body.x})});\n}\n"
    url = "function f(req) {\n  return fetch('https://' + req.query.host + '/api', {method: 'GET'});\n}\n"
    assert taint_lite.findings("a.js", body, "javascript") == []
    assert [x.rule_id for x in taint_lite.findings("a.js", url, "javascript")] == ["TAINT-SSRF"]
    helper = "export async function check(p) {\n  return fetch(URL_BASE + '/rpc', {body: JSON.stringify({p})});\n}\n"
    route = 'import { check } from "./helper";\ncheck(req.body);\n'
    assert taint_cross.findings([("route.ts", route, "typescript"), ("helper.ts", helper, "typescript")]) == []
    go = 'func h(r *http.Request) {\n  u := r.FormValue("u")\n  http.NewRequest("GET", "http://" + u, nil)\n}\n'
    assert [x.rule_id for x in taint_lite.findings("a.go", go, "go")] == ["TAINT-SSRF"]   # Go 的網址是第二個參數:照舊
