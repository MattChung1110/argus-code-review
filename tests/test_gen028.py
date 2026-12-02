"""第 28 代:最後一代。PHP 與兩層的跨檔案資料流、OpenAPI、沒有實驗功能。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PHP_PAGE = """<?php
require_once __DIR__ . '/lib/db.php';

class Page {
    public function show(UserRepo $repo) {
        $name = $_GET['name'];
        find_user($name);
        $repo->remove($_POST['id']);
        UserRepo::purge($_GET['all']);
        $other = new Cache();
        $other->remove($_GET['x']);
        find_user(intval($_GET['n']));
    }
}
"""
PHP_DB = """<?php
function find_user($name) {
    return mysqli_query($conn, "SELECT * FROM users WHERE name = '" . $name . "'");
}
"""
PHP_REPO = """<?php
class UserRepo {
    public function remove($id) {
        $this->db->query("DELETE FROM users WHERE id = " . $id);
    }
    public static function purge($flag) {
        exec("rm -rf /tmp/" . $flag);
    }
}
"""


def test_php_cross_file_require_static_and_objects():
    from codereview.dataflow import taint_cross

    files = [("web/page.php", PHP_PAGE, "php"), ("web/lib/db.php", PHP_DB, "php"), ("src/UserRepo.php", PHP_REPO, "php")]
    found = taint_cross.findings(files)
    got = sorted((f.line_start, f.rule_id) for f in found)
    assert (7, "TAINT-SQL") in got and (8, "TAINT-SQL") in got and (9, "TAINT-CMD") in got
    assert all(line not in (11, 12) for line, _r in got)            # 別的類別、intval 過的不報
    msg = next(f.message for f in found if f.line_start == 8)
    assert "src/UserRepo.php" in msg and "remove" in msg


ROUTE = 'import { show } from "./service";\napp.get("/u", (req, res) => {\n  show(req.query.name);\n  show("x");\n});\n'
SERVICE = 'import { find } from "./repo";\nexport function show(who) {\n  const label = "user:" + who;\n  return find(who);\n}\n'
REPO = 'export function find(name) {\n  return db.query("SELECT * FROM users WHERE name = \'" + name + "\'");\n}\n'


def test_cross_file_through_two_files():
    """路由 → 服務 → 資料存取:外部輸入經過兩層檔案才流到 SQL。"""
    from codereview.dataflow import taint_cross

    found = taint_cross.findings([("route.js", ROUTE, "javascript"), ("service.js", SERVICE, "javascript"),
                                  ("repo.js", REPO, "javascript")])
    assert [(f.file_path, f.line_start, f.rule_id) for f in found] == [("route.js", 3, "TAINT-SQL")]
    message = found[0].message
    assert "service.js 的 show()" in message and "再傳給 repo.js 的 find()" in message and "第 2 行" in message


def test_cross_file_chain_stops_at_cycles_and_sanitizers():
    from codereview.dataflow import taint_cross

    a = 'import { b } from "./b";\nexport function a(x) { return b(x); }\na(req.query.q);\n'
    b = 'import { a } from "./a";\nexport function b(y) { return a(y); }\n'
    assert taint_cross.findings([("a.js", a, "javascript"), ("b.js", b, "javascript")]) == []     # 互相呼叫、沒有落點
    clean = 'import { find } from "./repo";\nexport function show(who) {\n  return find(parseInt(who));\n}\n'
    assert taint_cross.findings([("route.js", ROUTE, "javascript"), ("service.js", clean, "javascript"),
                                 ("repo.js", REPO, "javascript")]) == []


def test_go_and_java_chains():
    from codereview.dataflow import taint_cross

    handler = 'package api\n\nimport "shop/svc"\n\nfunc H(r *http.Request) {\n\tsvc.Show(r.FormValue("q"))\n}\n'
    service = 'package svc\n\nimport "shop/store"\n\nfunc Show(q string) {\n\tstore.Find(q)\n}\n'
    store = 'package store\n\nfunc Find(id string) {\n\tdb.Query("SELECT * FROM t WHERE id = " + id)\n}\n'
    found = taint_cross.findings([("api/h.go", handler, "go"), ("svc/s.go", service, "go"), ("store/d.go", store, "go")])
    assert [(f.file_path, f.line_start) for f in found] == [("api/h.go", 6)]


OPENAPI = '''openapi: 3.0.3
info:
  title: Shop
servers:
  - url: http://api.shop.example
  - url: http://localhost:8080
paths:
  /orders:
    get:
      security: []
      responses: {}
    post:
      summary: create
      security: []
      responses: {}
    delete:
      responses: {}
components:
  schemas: {}
'''
SECURED = '''openapi: 3.0.3
servers:
  - url: https://api.shop.example
paths:
  /orders:
    post:
      security:
        - key: []
components:
  securitySchemes:
    key:
      type: apiKey
      in: query
      name: api_key
'''


def test_openapi_rules():
    from codereview.analyzers import infra_checks

    assert infra_checks.kind_of("api/openapi.yaml", OPENAPI) == "openapi"
    found = infra_checks.findings("api/openapi.yaml", OPENAPI)
    assert [(f.rule_id, f.line_start) for f in found] == [("OAS001", 5), ("OAS003", 14), ("OAS002", 7)]
    secured = infra_checks.findings("api/openapi.yaml", SECURED)
    assert [(f.rule_id, f.line_start) for f in secured] == [("OAS004", 13)]
    assert infra_checks.kind_of("config.yaml", "name: x\nservers:\n  - url: http://a\n") != "openapi"


def test_no_experimental_features_remain_anywhere():
    """100 輪結束時沒有任何實驗功能:程式、畫面(含示範用的假後端)、翻譯、README、能力地圖、點子池都一樣。
    使用說明裡只剩「沒有實驗功能了」那一段歷史說明。"""
    import re

    product = [*(ROOT / "src").rglob("*.py"), *(ROOT / "src").rglob("*.json"), *(ROOT / "ui").rglob("*.qml"),
               *(ROOT / "ui" / "i18n").glob("*.ts"), ROOT / "ui/i18n/en.json", ROOT / "README.md", ROOT / "README.zh-TW.md"]
    for path in product:
        text = path.read_text(encoding="utf-8", errors="replace")
        assert "實驗" not in text, path
        # 英文的 experiment(al) 只看英文與中文的檔案:葡萄牙文的 experimente(試試看)是正常的字
        if not path.name.startswith("argus_") or path.name in ("argus_en.ts", "argus_zh_CN.ts"):
            assert not re.search(r"\b[Ee]xperiment", text), path
    manual = (ROOT / "docs/使用說明.md").read_text(encoding="utf-8")
    history = manual[manual.index("## 沒有實驗功能了"):]
    history = history[:history.index("\n## ", 4)] if "\n## " in history[4:] else history
    assert manual.replace(history, "").count("實驗") == 0
    for name in ("CAPABILITIES.md", "POOL.md"):
        text = (ROOT / "docs/evolution" / name).read_text(encoding="utf-8")
        assert "實驗中" not in text and "(實驗)" not in text, name


def _chain(levels: int) -> list[tuple[str, str, str]]:
    """route.js → m1.js → … → m{levels}.js,最後一個組 SQL。"""
    files = [("route.js", 'import { f1 } from "./m1";\nf1(req.query.q);\n', "javascript")]
    for i in range(1, levels):
        files.append((f"m{i}.js", f'import {{ f{i + 1} }} from "./m{i + 1}";\nexport function f{i}(v) {{ return f{i + 1}(v); }}\n',
                      "javascript"))
    files.append((f"m{levels}.js", f'export function f{levels}(v) {{\n  return db.query("SELECT " + v);\n}}\n', "javascript"))
    return files


def test_cross_file_depth_is_limited():
    from codereview.dataflow import taint_cross

    assert len(taint_cross.findings(_chain(1))) == 1
    assert len(taint_cross.findings(_chain(3))) == 1                     # 經過三層檔案
    assert taint_cross.findings(_chain(6)) == []                         # 太深的不追(避免大專案越算越久)


def test_php_plain_include_and_swagger_two():
    from codereview.analyzers import infra_checks
    from codereview.dataflow import taint_cross

    page = "<?php\ninclude 'helpers.php';\nrun_it($_GET['c']);\n"
    helpers = "<?php\nfunction run_it($c) {\n    system('ls ' . $c);\n}\n"
    found = taint_cross.findings([("p/page.php", page, "php"), ("p/helpers.php", helpers, "php")])
    assert [(f.line_start, f.rule_id) for f in found] == [(3, "TAINT-CMD")]
    swagger = 'swagger: "2.0"\nschemes: [http]\npaths:\n  /a:\n    get: {}\n'
    assert [f.rule_id for f in infra_checks.findings("swagger.yml", swagger)] == ["OAS001", "OAS002"]


def test_openapi_in_a_full_scan(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "api"
    root.mkdir()
    (root / "openapi.yaml").write_text(OPENAPI, encoding="utf-8")
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    assert {"OAS001", "OAS002", "OAS003"} <= {f.rule_id for f in result.findings}


OPENAPI_JSON = """{
  "openapi": "3.0.1",
  "servers": [
    {"url": "http://api.example.org"}
  ],
  "paths": {
    "/orders": {
      "post": {
        "security": [],
        "responses": {}
      }
    }
  }
}
"""


def test_openapi_json_specs_are_found_and_checked(tmp_path):
    from codereview.analyzers import infra_checks
    from codereview.discovery import discover

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "openapi.json").write_text(OPENAPI_JSON, encoding="utf-8")
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    assert [(f.path, f.language) for f in discover(tmp_path) if f.path.endswith(".json")] == [("docs/openapi.json", "yaml")]
    found = infra_checks.findings("docs/openapi.json", OPENAPI_JSON)
    assert sorted(f.rule_id for f in found) == ["OAS001", "OAS002", "OAS003"]


def test_hundred_round_report_generator():
    import importlib.util

    spec = importlib.util.spec_from_file_location("report100", ROOT / "scripts/evolve/report100.py")
    report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report)
    table = "| 輪 | 深化 | 其他項目 | 狀態 | 一句話成果 |\n| --- | --- | --- | --- | --- |\n" \
            "| 1 | 跨檔案:PHP | | 完成 | 做好了 |\n| 2 | 補測試 | | 未開始 | |\n"
    assert report.rounds(table) == [(1, "跨檔案:PHP", "做好了"), (2, "補測試", "")]
    assert [report.kind_of(t) for t in ("補測試", "補強(二)", "移除:週報", "轉正:SARIF", "使用說明", "檢測、選擇、第 1 代報告",
                                        "更多金鑰格式")] == ["測試", "補強", "清掉實驗功能", "轉正", "文件", "量測與報告", "新功能"]
    states = report.state_rows()
    assert states[27][1] == "5.0" and "金鑰 15 種" in states[27][5]          # 只讀「演化史」那一張表
    text = report.build(27, 27)
    assert "## 第 27 代(第 1–10 輪)" in text and "找到 10 個輪次的提交" in text


def test_descriptions_no_longer_say_flows_stay_in_one_file():
    """第 26–28 代加了跨檔案:檢查項目、規則說明、可信度的依據不能再說「不跨檔案」。"""
    from codereview.checks.catalog import CATALOG
    from codereview.knowledge.rules_data import CHECKS

    flow = next(c for c in CATALOG if c.id == "flow-lite")
    assert "不跨檔案" not in flow.what and "其他檔案" in flow.what
    assert "不跨檔案" not in CHECKS["flow-lite"][0]
    assert "不跨檔案" not in (ROOT / "src/codereview/trust/tiers.py").read_text(encoding="utf-8")
