"""第 19 代:新語言的匯入關係、Python 以外的資料流。"""
from __future__ import annotations


def _imports(files):
    from codereview.parsing.generic_parser import parse_generic_files

    return {p.path: p.imports for p in parse_generic_files(files)}


# ---- 第 1 輪:Kotlin、Scala、Rust 的匯入 ----
def test_kotlin_and_scala_imports_link_to_project_files():
    files = [
        ("src/main/kotlin/shop/Repo.kt", "kotlin", "package shop\n\nclass Repo\n"),
        ("src/main/kotlin/shop/web/Api.kt", "kotlin", "package shop.web\n\nimport shop.Repo\nimport java.util.UUID\n"),
        ("src/main/java/shop/Legacy.java", "java", "package shop;\n\npublic class Legacy {}\n"),
        ("src/main/kotlin/shop/Use.kt", "kotlin", "package shop\n\nimport shop.Legacy as Old\n"),
        ("app/Main.scala", "scala", "package app\n\nimport shop.{Repo, Legacy}\nimport scala.util._\n"),
    ]
    found = _imports(files)
    assert found["src/main/kotlin/shop/web/Api.kt"] == ["src.main.kotlin.shop.Repo"]
    assert found["src/main/kotlin/shop/Use.kt"] == ["src.main.java.shop.Legacy"]          # Kotlin 匯入 Java 的類別
    assert found["app/Main.scala"] == ["src.main.java.shop.Legacy", "src.main.kotlin.shop.Repo"]


def test_rust_mod_and_use_link_to_project_files():
    files = [
        ("src/main.rs", "rust", "mod db;\nmod web;\nuse crate::db::pool::Pool;\n"),
        ("src/db/mod.rs", "rust", "pub mod pool;\n"),
        ("src/db/pool.rs", "rust", "pub struct Pool;\n"),
        ("src/web.rs", "rust", "mod handlers;\nuse super::db::pool;\n"),
        ("src/web/handlers.rs", "rust", "use crate::web;\n"),
    ]
    found = _imports(files)
    assert found["src/main.rs"] == ["src.db.mod", "src.db.pool", "src.web"]
    assert found["src/db/mod.rs"] == ["src.db.pool"]
    assert found["src/web.rs"] == ["src.db.pool", "src.web.handlers"]
    assert found["src/web/handlers.rs"] == ["src.web"]


def test_language_board_shows_the_graph_for_new_languages():
    from codereview.checks.catalog import language_support

    rows = {r["language"]: r for r in language_support({})}
    assert rows["kotlin"]["graph"] and rows["rust"]["graph"] and rows["scala"]["graph"] and not rows["swift"]["graph"]



# ---- 第 2 輪:JavaScript / TypeScript 的資料流 ----
def _flows(text, language="javascript", path="app.js"):
    from codereview.dataflow.taint_lite import findings

    return [(f.rule_id, f.line_start) for f in findings(path, text, language)]


def test_js_request_value_flows_into_sql_and_command():
    text = """const express = require('express')
app.get('/user', async (req, res) => {
  const id = req.query.id
  const sql = "SELECT * FROM users WHERE id = " + id
  const rows = await db.query(sql)
  exec(`ping ${req.query.host}`)
  res.send('<p>' + id + '</p>')
})
"""
    assert _flows(text) == [("TAINT-SQL", 5), ("TAINT-CMD", 6), ("TAINT-XSS", 7)]


def test_js_parameterised_and_sanitised_values_are_not_reported():
    text = """app.get('/user', async (req, res) => {
  const id = req.query.id
  await db.query('SELECT * FROM users WHERE id = ?', [id])
  const n = parseInt(req.query.n, 10)
  await db.query('SELECT * FROM t LIMIT ' + n)
  const name = req.body.name
  const safe = escapeHtml(name)
  res.send('<p>' + safe + '</p>')
  execFile('ping', [req.query.host])
})
"""
    assert _flows(text) == []


def test_js_destructuring_and_reassignment():
    text = """function handler(req, res) {
  const { file, mode } = req.query
  fs.readFile('/srv/' + file, () => {})
  let target = req.query.next
  target = '/home'
  res.redirect(target)
}
"""
    assert _flows(text) == [("TAINT-PATH", 3)]


def test_ts_browser_sources_and_new_function_scope():
    text = """export function show(): void {
  const q: string = location.search
  document.getElementById('out')!.innerHTML = q
}
export function other(): void {
  document.getElementById('out')!.innerHTML = q
}
"""
    assert _flows(text, "typescript", "page.ts") == [("TAINT-XSS", 3)]          # 另一個函式的 q 不是同一個變數


def test_scan_reports_js_dataflow(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "web"
    root.mkdir()
    (root / "server.js").write_text("app.get('/a', (req, res) => {\n  const n = req.query.n\n  eval(n)\n})\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    hit = [f for f in result.findings if f.rule_id == "TAINT-EVAL" and f.file_path == "server.js"]
    assert hit and hit[0].source == "taint-lite" and "第 2 行的 n" in hit[0].message



# ---- 第 3 輪:同一個檔案裡跨函式 ----
def test_js_value_passed_to_another_function_is_followed():
    text = """function findUser(db, id) {
  return db.query('SELECT * FROM users WHERE id = ' + id)
}
function render(res, name) {
  res.send('<h1>' + name + '</h1>')
}
const relay = (cmd) => {
  runIt(cmd)
}
function runIt(c) {
  exec('sh -c ' + c)
}
app.get('/u', (req, res) => {
  findUser(db, req.query.id)
  render(res, 'fixed title')
  relay(req.body.cmd)
})
"""
    found = _flows(text)
    assert ("TAINT-SQL", 2) in found and ("TAINT-CMD", 11) in found          # 兩層:relay → runIt
    assert not any(line == 5 for _rule, line in found)                       # render 只收到寫死的字
    from codereview.dataflow.taint_lite import findings

    message = next(f.message for f in findings("a.js", text, "javascript") if f.line_start == 2)
    assert "呼叫 findUser 時傳入的 req.query" in message


def test_sanitised_argument_does_not_taint_the_parameter():
    text = """function show(res, n) {
  res.send('<b>' + n + '</b>')
}
app.get('/n', (req, res) => {
  show(res, parseInt(req.query.n, 10))
})
"""
    assert _flows(text) == []



# ---- 第 4 輪:PHP ----
def test_php_request_values_flow_into_sinks():
    text = """<?php
$id = $_GET['id'];
$sql = "SELECT * FROM users WHERE id = " . $id;
$rows = mysqli_query($conn, $sql);
system($_POST['cmd']);
echo "<p>" . $_GET['name'] . "</p>";
$file = $_GET['f'];
readfile('/srv/' . $file);
header("Location: " . $_GET['next']);
"""
    assert _flows(text, "php", "a.php") == [("TAINT-SQL", 4), ("TAINT-CMD", 5), ("TAINT-XSS", 6), ("TAINT-PATH", 8),
                                             ("TAINT-REDIRECT", 9)]


def test_php_safe_forms_are_not_reported():
    text = """<?php
$id = intval($_GET['id']);
mysqli_query($conn, "SELECT * FROM users WHERE id = " . $id);
$stmt = $pdo->prepare('SELECT * FROM users WHERE name = ?');
$stmt->execute([$_GET['name']]);
echo htmlspecialchars($_GET['q']);
system('ls ' . escapeshellarg($_GET['dir']));
"""
    assert _flows(text, "php", "a.php") == []


def test_php_function_parameters_follow_calls():
    text = """<?php
function find($db, $name) {
    return $db->query("SELECT * FROM t WHERE name = '$name'");
}
find($db, $_GET['name']);
"""
    assert _flows(text, "php", "a.php") == [("TAINT-SQL", 3)]



# ---- 第 5 輪:Java ----
def test_java_spring_and_servlet_inputs():
    text = """@RestController
public class UserController {
    @GetMapping("/user")
    public List<User> find(@RequestParam String name, Model model) {
        String sql = "SELECT * FROM users WHERE name = '" + name + "'";
        return jdbcTemplate.query(sql, mapper);
    }
    public void raw(HttpServletRequest request, HttpServletResponse response) throws IOException {
        String host = request.getParameter("host");
        Runtime.getRuntime().exec("ping " + host);
        response.getWriter().write("<p>" + request.getParameter("q") + "</p>");
        response.sendRedirect(request.getParameter("next"));
    }
    public void safe(@RequestParam String id, HttpServletRequest request) throws Exception {
        int n = Integer.parseInt(request.getParameter("n"));
        stmt.executeQuery("SELECT * FROM t LIMIT " + n);
        PreparedStatement ps = conn.prepareStatement("SELECT * FROM t WHERE id = ?");
        ps.setString(1, id);
    }
}
"""
    assert _flows(text, "java", "UserController.java") == [("TAINT-SQL", 6), ("TAINT-CMD", 10), ("TAINT-XSS", 11),
                                                           ("TAINT-REDIRECT", 12)]


def test_scan_reports_php_and_java_flows(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "mixed"
    root.mkdir()
    (root / "a.php").write_text("<?php\n$f = $_GET['f'];\nreadfile($f);\n", encoding="utf-8")
    (root / "A.java").write_text("public class A {\n    public void go(@PathVariable String p) {\n        new File(p);\n    }\n}\n",
                                 encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    got = {(f.rule_id, f.file_path) for f in result.findings if f.source == "taint-lite"}
    assert got == {("TAINT-PATH", "a.php"), ("TAINT-PATH", "A.java")}



# ---- 第 6 輪:Go 與 C# ----
def test_go_handler_inputs():
    text = """func handler(w http.ResponseWriter, r *http.Request) {
	name := r.URL.Query().Get("name")
	rows, err := db.Query("SELECT * FROM users WHERE name = '" + name + "'")
	fmt.Fprintf(w, "<p>%s</p>", name)
	safe, _ := strconv.Atoi(r.FormValue("n"))
	db.Query("SELECT * FROM t WHERE id = $1", safe)
	http.Redirect(w, r, r.FormValue("next"), 302)
}
func helper(path string) {
	os.ReadFile(path)
}
func caller(w http.ResponseWriter, r *http.Request) {
	helper(r.FormValue("p"))
}
"""
    assert _flows(text, "go", "main.go") == [("TAINT-SQL", 3), ("TAINT-XSS", 4), ("TAINT-REDIRECT", 7), ("TAINT-PATH", 10)]


def test_csharp_controller_inputs():
    text = """public class ItemsController : Controller
{
    public IActionResult Find([FromQuery] string name)
    {
        var sql = $"SELECT * FROM Items WHERE Name = '{name}'";
        var items = _db.Items.FromSqlRaw(sql).ToList();
        return Content("<b>" + name + "</b>", "text/html");
    }
    public IActionResult Safe([FromQuery] string id)
    {
        var n = int.Parse(Request.Query["n"]);
        var items = _db.Items.FromSqlRaw("SELECT * FROM Items WHERE Id = {0}", id);
        return Redirect(Request.Query["next"]);
    }
}
"""
    assert _flows(text, "csharp", "ItemsController.cs") == [("TAINT-SQL", 6), ("TAINT-XSS", 7), ("TAINT-REDIRECT", 13)]



# ---- 第 9 輪:補強 ----
def test_lite_flows_are_review_tier_with_their_own_basis():
    from codereview.trust import tiers

    grades = tiers.grade([{"fingerprint": "f1", "rule_id": "TAINT-SQL", "source": "taint-lite", "severity": "high",
                           "confidence": 1.0, "verified": True, "file_path": "a.js", "line_start": 3}])
    assert grades["f1"]["tier"] == "review" and "逐行追到的資料流" in grades["f1"]["basis"][0]   # 第 28 代:部分語言跨檔案,不再寫「同一個檔案裡」


def test_big_file_stays_fast():
    import time

    from codereview.dataflow.taint_lite import findings

    parts = [f"function f{i}(a, b) {{\n  const y = req.query.q{i}\n  db.query('SELECT ' + y)\n  f{(i + 1) % 400}(a, y)\n}}\n"
             for i in range(400)]
    start = time.perf_counter()
    found = findings("big.js", "\n".join(parts) * 3, "javascript")
    assert len(found) == 1200 and time.perf_counter() - start < 5


def test_strings_and_comments_do_not_start_flows():
    text = """// const id = req.query.id
/* db.query('SELECT ' + id) */
const label = 'req.query is documented here'
db.query('SELECT * FROM t WHERE x = ' + label)
"""
    assert _flows(text) == []
