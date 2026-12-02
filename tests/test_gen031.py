"""第 31 代:資料流更準、速度與記憶體(不加新語言)。"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

CASES = [
    ("js destructured params", "javascript", True,
     "router.get('/u', async ({ query }, res) => {\n  const rows = await db.query(`SELECT * FROM u WHERE n = '${query.name}'`);\n});\n"),
    ("js destructure from req", "javascript", True,
     "app.get('/u', (req, res) => {\n  const { name } = req.query;\n  db.query('SELECT * FROM u WHERE n = ' + name);\n});\n"),
    ("js await template", "javascript", True,
     "async function f(req) {\n  const id = req.params.id;\n  return await knex.raw(`DELETE FROM t WHERE id = ${id}`);\n}\n"),
    ("js spread into exec", "javascript", True,
     "function f(req) {\n  const args = req.body.args;\n  child_process.exec(`git ${args}`);\n}\n"),
    ("js String() still tainted", "javascript", True,
     "function f(req) {\n  const n = String(req.query.n);\n  db.query('SELECT * FROM u WHERE n = ' + n);\n}\n"),
    ("js Number() safe", "javascript", False,
     "function f(req) {\n  const n = Number(req.query.n);\n  db.query('SELECT * FROM u WHERE id = ' + n);\n}\n"),
    ("js ternary", "javascript", True,
     "function f(req) {\n  const order = req.query.o ? req.query.o : 'id';\n  db.query('SELECT * FROM u ORDER BY ' + order);\n}\n"),
    ("js allowlist includes safe", "javascript", False,
     "function f(req) {\n  const col = req.query.c;\n  if (!['id','name'].includes(col)) return;\n  db.query('SELECT * FROM u ORDER BY ' + col);\n}\n"),
    ("php concat assign", "php", True,
     "<?php\n$sql = \"SELECT * FROM u WHERE n = '\";\n$sql .= $_GET['n'] . \"'\";\nmysqli_query($c, $sql);\n"),
    ("java string builder", "java", True,
     "public class A {\n  public void f(@RequestParam String n) {\n    StringBuilder sb = new StringBuilder(\"SELECT * FROM u WHERE n = '\");\n    sb.append(n);\n    stmt.executeQuery(sb.toString());\n  }\n}\n"),
    ("go sprintf", "go", True,
     "func h(r *http.Request) {\n\tq := fmt.Sprintf(\"SELECT * FROM u WHERE n = '%s'\", r.FormValue(\"n\"))\n\tdb.Query(q)\n}\n"),
    ("csharp interpolation", "csharp", True,
     "public class C {\n  public void M([FromQuery] string n) {\n    var cmd = new SqlCommand($\"SELECT * FROM u WHERE n = '{n}'\", conn);\n  }\n}\n"),
]


@pytest.mark.parametrize("name,language,vulnerable,code", CASES, ids=[c[0] for c in CASES])
def test_common_real_world_forms(name, language, vulnerable, code):
    """真實專案常見的寫法:解構的請求、白名單檢查、.= 與 StringBuilder.append 組字串,以及原本就對的對照。"""
    from codereview.dataflow import taint_lite

    found = taint_lite.findings("x", code, language)
    assert bool(found) == vulnerable, (name, [f.rule_id for f in found])


def test_benchmark_has_the_common_forms_and_gets_them_right():
    from codereview.trust import benchmark
    from codereview.trust.corpus import CASES

    picked = [c for c in CASES if c["path"].startswith("forms/")]
    assert len(picked) == 4
    result = benchmark.run(cases=picked)
    assert {row["name"]: row["outcome"] for row in result["cases"]} == {
        c["name"]: ("caught" if c["line"] else "clean") for c in picked}


def test_faster_checks_still_find_the_same_things():
    from codereview.analyzers import logic_checks, more_checks

    clock = "import time\n\ndef f():\n    start = time.time()\n    work()\n    return time.time() - start\n"
    assert [f.rule_id for f in logic_checks.logic_findings("a.py", clock, "a")] == ["LGC007"]
    division = "def avg(xs):\n    return sum(xs) / len(xs)\n\ndef safe(xs):\n    if not xs:\n        return 0\n    return sum(xs) / len(xs)\n"
    assert [(f.rule_id, f.line_start) for f in logic_checks.logic_findings("b.py", division, "b")] == [("LGC003", 2)]
    mass = "def create(request):\n    data = request.json\n    return User(**data)\n"
    assert [f.rule_id for f in more_checks.python_findings("c.py", mass, "c")] == ["MASS001"]


def test_trust_grades_share_repeated_text():
    import json

    from codereview.desktop.backend import _share_grades

    raw = json.dumps({f"fp{i}": {"tier": "review", "label": "需要人看", "basis": ["這是逐行比對寫法的規則", f"第 {i % 3} 種"],
                                 "sources": ["taint-lite"]} for i in range(300)})
    grades = _share_grades(json.loads(raw))
    assert grades["fp0"]["basis"] is grades["fp3"]["basis"] and grades["fp0"]["basis"] is not grades["fp1"]["basis"]
    assert grades["fp0"]["sources"] is grades["fp299"]["sources"] and grades["fp5"]["basis"] == ["這是逐行比對寫法的規則", "第 2 種"]
    assert _share_grades({"odd": "not a dict", "x": {"basis": [1, 2]}}) == {"odd": "not a dict", "x": {"basis": [1, 2]}}


def test_opened_project_rows_keep_their_tier_after_sharing(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "app"
    root.mkdir()
    for i in range(6):
        (root / f"m{i}.js").write_text(f"function f{i}(req) {{\n  db.query('SELECT * FROM t WHERE id = ' + req.query.id);\n}}\n",
                                       encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    flows = [d for d in backend._rows if d["rule_id"] == "TAINT-SQL"]
    assert len(flows) == 6 and all(d["tier"] and d["tierBasis"] for d in flows)   # 和逐行規則都報:兩個來源
    assert flows[0]["tierBasis"] is flows[1]["tierBasis"]                   # 同樣的依據是同一份
    assert backend._findings.rowCount() >= 6


def test_common_forms_in_a_full_scan(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "forms"
    root.mkdir()
    for i, (name, language, vulnerable, code) in enumerate(CASES):
        ext = {"javascript": "js", "php": "php", "java": "java", "go": "go", "csharp": "cs"}[language]
        (root / f"c{i}.{ext}").write_text(code, encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    flagged = {f.file_path for f in result.findings if f.rule_id.startswith("TAINT-")}
    for i, (name, language, vulnerable, _code) in enumerate(CASES):
        ext = {"javascript": "js", "php": "php", "java": "java", "go": "go", "csharp": "cs"}[language]
        assert (f"c{i}.{ext}" in flagged) == vulnerable, name


def test_new_forms_work_across_files():
    from codereview.dataflow import taint_cross

    route = 'import { find } from "./repo";\nrouter.get("/", async ({ query }, res) => {\n  return find(query.id);\n});\n'
    repo = 'export function find(id) {\n  const sb = [];\n  sb.push(id);\n  return db.query("SELECT * FROM t WHERE id = " + sb.join(""));\n}\n'
    found = taint_cross.findings([("r.js", route, "javascript"), ("repo.js", repo, "javascript")])
    assert [(f.file_path, f.line_start, f.rule_id) for f in found] == [("r.js", 3, "TAINT-SQL")]
