"""第 27 代:檢測方式與範圍(更多金鑰格式、更多語言的跨檔案資料流)。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 假的金鑰:每一個都拆成兩段,這個測試檔本身不會被當成外洩
SAMPLES = {
    "OpenAI": "sk-proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2",
    "GitHub": "github_pat_" + "11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz0123",
    "GitLab": "glpat-" + "abcdefghij0123456789",
    "Slack": "https://hooks.slack.com/services/" + "T0123ABCD/B0123ABCD/abcdefghijklmnopqrstuvwx",
    "Google": "AIza" + "SyA1234567890abcdefghijklmnopqrstuv",
    "Stripe": "sk_live_" + "0123456789abcdefABCDEF",
    "SendGrid": "SG." + "abcdefghijklmnopqrstuv" + "." + "abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG",
    "npm": "npm_" + "abcdefghijklmnopqrstuvwxyz0123456789",
    "Hugging Face": "hf_" + "abcdefghijklmnopqrstuvwxyzABCDEFGH",
    "Azure 儲存體": "AccountKey=" + "A" * 86 + "==",
    "Telegram 機器人": "123456789:AA" + "abcdefghijklmnopqrstuvwxyz0123456",
    "Shopify": "shpat_" + "0123456789abcdef0123456789abcdef",
    "DigitalOcean": "dop_v1_" + "a" * 64,
}


def test_more_service_token_formats_are_found_and_named():
    from codereview.analyzers.secrets import secret_findings

    for service, token in SAMPLES.items():
        found = secret_findings("cfg.py", f"KEY_VALUE = {token!r}\n")
        assert found and found[0].rule_id == "SEC004", service
        assert f"{service} 的" in found[0].message, (service, found[0].message)
        assert token not in found[0].snippet and token[-12:] not in found[0].snippet, service


def test_detection_and_ai_masking_use_the_same_formats():
    from codereview.ai.redact import mask_secrets

    for service, token in SAMPLES.items():
        assert token[-12:] not in mask_secrets(f"x = {token}"), service


def test_token_formats_do_not_match_ordinary_text():
    from codereview.analyzers.secrets import secret_findings

    ordinary = ("sk-learn is a library", "npm_install_helper()", "hf_hub_download(repo)", "SG.example.com",
                "AccountKey=short", "shpat_short", "the answer is 123456789:AA")
    for text in ordinary:
        assert not [f for f in secret_findings("a.py", text) if f.rule_id == "SEC004"], text


DB = """export function findUser(name) {
  return db.query("SELECT * FROM users WHERE name = '" + name + "'");
}
export default function removeUser(id) {
  return db.query("DELETE FROM users WHERE id = " + id);
}
"""
EXEC = """function run(cmd) {
  return child_process.exec("ls " + cmd);
}
module.exports = { run };
"""
ROUTES = """import * as users from "./db";
import removeUser from "./db";
const tools = require("./exec");

app.get("/a", (req, res) => {
  users.findUser(req.query.name);
  removeUser(req.params.id);
  tools.run(req.body.cmd);
  users.findUser("literal");
  other.findUser(req.query.name);
});
"""


def test_cross_file_namespace_and_default_imports():
    from codereview.dataflow import taint_cross

    files = [("routes.js", ROUTES, "javascript"), ("db.js", DB, "javascript"), ("exec.js", EXEC, "javascript")]
    found = taint_cross.findings(files)
    got = sorted((f.line_start, f.rule_id) for f in found)
    assert got == [(6, "TAINT-SQL"), (7, "TAINT-SQL"), (8, "TAINT-CMD")]
    first = next(f for f in found if f.line_start == 6)
    assert "users.findUser" in first.message and "__ARGUSNS__" not in first.message and "db.js" in first.message
    assert first.snippet.startswith("users.findUser(")                       # 片段是原本的那一行,不是改寫過的
    assert taint_cross._imports(ROUTES) == [("users", "*", "./db"), ("removeUser", "default", "./db"),
                                           ("tools", "*", "./exec")]


def test_cross_file_mixed_default_and_named_import():
    from codereview.dataflow import taint_cross

    route = 'import removeUser, { findUser } from "./db";\nfindUser(req.query.n);\nremoveUser(req.query.id);\n'
    found = taint_cross.findings([("r.ts", route, "typescript"), ("db.ts", DB, "typescript")])
    assert sorted(f.line_start for f in found) == [2, 3]


GO_HANDLER = """package api

import (
\t"net/http"
\tstore "example.com/shop/internal/db"
\t"example.com/shop/internal/run"
)

func Handle(w http.ResponseWriter, r *http.Request) {
\tname := r.FormValue("name")
\tlookup(name)
\tstore.FindUser(r.FormValue("id"))
\trun.Shell(r.URL.Query().Get("c"))
\tstore.FindUser("literal")
}
"""
GO_HELPER = """package api

func lookup(name string) {
\tdb.Query("SELECT * FROM t WHERE name = '" + name + "'")
}
"""
GO_DB = """package db

func FindUser(id string) {
\tconn.Query("SELECT * FROM users WHERE id = " + id)
}

func safe(id string) {
\tconn.Query("SELECT * FROM users WHERE id = ?", id)
}
"""
GO_RUN = """package run

func Shell(c string) {
\texec.Command("sh", "-c", "ls " + c)
}
"""


def test_go_cross_file_same_package_and_project_imports():
    from codereview.dataflow import taint_cross

    files = [("internal/api/handler.go", GO_HANDLER, "go"), ("internal/api/helper.go", GO_HELPER, "go"),
             ("internal/db/users.go", GO_DB, "go"), ("internal/run/run.go", GO_RUN, "go"),
             ("internal/api/handler_test.go", "package api\nfunc TestX() { lookup(\"x\") }\n", "go")]
    found = taint_cross.findings(files)
    got = sorted((f.file_path, f.line_start, f.rule_id) for f in found)
    assert ("internal/api/handler.go", 11, "TAINT-SQL") in got                  # 同一個 package 的 lookup
    assert ("internal/api/handler.go", 12, "TAINT-SQL") in got                  # 別名 store 的 FindUser
    assert all(line != 14 for _p, line, _r in got)                              # 寫死的值不報
    msg = next(f.message for f in found if f.line_start == 12)
    assert "store.FindUser" in msg and "internal/db/users.go" in msg
    assert taint_cross._go_imports(GO_HANDLER) == [("http", "net/http"), ("store", "example.com/shop/internal/db"),
                                                  ("run", "example.com/shop/internal/run")]


def test_go_cross_file_ignores_other_packages_in_the_same_folder():
    from codereview.dataflow import taint_cross

    other = "package api_test\n\nfunc lookup(name string) {\n\tdb.Query(\"SELECT \" + name)\n}\n"
    caller = "package api\n\nfunc H(r *http.Request) {\n\tlookup(r.FormValue(\"q\"))\n}\n"
    found = taint_cross.findings([("api/a.go", caller, "go"), ("api/b.go", other, "go")])
    assert found == []


JAVA_CONTROLLER = """package shop.web;

@RestController
public class UserController {
    private final UserService userService;

    @GetMapping("/u")
    public String show(@RequestParam String name) {
        userService.findByName(name);
        UserDao.remove(name);
        userService.safeFind(name);
        return "ok";
    }
}
"""
JAVA_SERVICE = """package shop.service;

public class UserService {
    public List<User> findByName(String name) {
        return jdbc.query("SELECT * FROM users WHERE name = '" + name + "'", mapper);
    }
    public List<User> safeFind(String name) {
        return jdbc.query("SELECT * FROM users WHERE name = ?", mapper, name);
    }
}
"""
JAVA_DAO = """package shop.dao;

public class UserDao {
    public static void remove(String id) {
        stmt.executeUpdate("DELETE FROM users WHERE id = " + id);
    }
}
"""
KOTLIN_CONTROLLER = """class Api(private val users: UserService) {
    @GetMapping("/k")
    fun k(@RequestParam q: String) {
        users.findByName(q)
    }
}
"""


def test_jvm_cross_file_static_calls_and_injected_services():
    from codereview.dataflow import taint_cross

    files = [("web/UserController.java", JAVA_CONTROLLER, "java"), ("service/UserService.java", JAVA_SERVICE, "java"),
             ("dao/UserDao.java", JAVA_DAO, "java"), ("web/Api.kt", KOTLIN_CONTROLLER, "kotlin")]
    found = taint_cross.findings(files)
    got = sorted((f.file_path, f.line_start, f.rule_id) for f in found)
    assert ("web/UserController.java", 9, "TAINT-SQL") in got                 # 注入的 userService
    assert ("web/UserController.java", 10, "TAINT-SQL") in got                # 靜態呼叫 UserDao.remove
    assert all(line != 11 for _p, line, _r in got)                            # 參數化查詢不報
    assert ("web/Api.kt", 4, "TAINT-SQL") in got                              # Kotlin 呼叫 Java 的類別
    msg = next(f.message for f in found if f.line_start == 9 and f.file_path.endswith(".java"))
    assert "userService.findByName" in msg and "service/UserService.java" in msg


def test_csharp_does_not_resolve_to_java_classes():
    from codereview.dataflow import taint_cross

    cs = "public class C {\n  public void M([FromQuery] string q) {\n    UserDao.remove(q);\n  }\n}\n"
    found = taint_cross.findings([("C.cs", cs, "csharp"), ("dao/UserDao.java", JAVA_DAO, "java")])
    assert found == []


def test_false_positives_from_real_projects():
    """第 27 代第 5 輪:在本機幾個真實專案上跑,看到的誤報。"""
    from codereview.dataflow import taint_lite

    def rules(code):
        return [x.rule_id for x in taint_lite.findings("a.js", code, "javascript")]

    # 寫進 location.search 是轉頁,不是讀外部輸入;p.run() 也不是 SQL
    assert rules('function f(p) {\n  if (p.run) p.run(); else location.search = "?screen=" + p.go;\n}\n') == []
    # 主機固定、外部輸入只在路徑裡:不是 SSRF
    assert rules("function f(req) {\n  const r = req.body;\n  fetch(base + '/storage/v1/' + r.path, {method: 'POST'});\n}\n") == []
    assert rules("function f(req) {\n  fetch(`${BASE}/api/${req.query.id}`);\n}\n") == []
    # 主機本身來自外部輸入:照樣報
    assert rules("function f(req) {\n  fetch('https://' + req.query.host + '/x');\n}\n") == ["TAINT-SSRF"]
    assert rules("function f(req) {\n  fetch(`https://${req.query.host}/x`);\n}\n") == ["TAINT-SSRF"]
    assert rules("function f(req) {\n  fetch(req.query.url);\n}\n") == ["TAINT-SSRF"]
    # 讀 location.search 照樣是外部輸入
    assert rules('function f() {\n  document.body.innerHTML = "<b>" + location.search;\n}\n') == ["TAINT-XSS"]


BICEP = '''param location string = resourceGroup().location
param adminPassword string = 'P@ssw0rd!2024'
@secure()
param apiKey string

resource st 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  properties: {
    allowBlobPublicAccess: true
    supportsHttpsTrafficOnly: false
    minimumTlsVersion: 'TLS1_0'
  }
}
resource fw 'Microsoft.Sql/servers/firewallRules@2021-11-01' = {
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '255.255.255.255'
  }
}
resource nsg 'Microsoft.Network/networkSecurityGroups@2023-04-01' = {
  properties: {
    securityRules: [
      {
        name: 'ssh'
        properties: {
          access: 'Allow'
          direction: 'Inbound'
          sourceAddressPrefix: '*'
          destinationPortRange: '22'
        }
      }
    ]
  }
}
'''


def test_bicep_rules():
    from codereview.analyzers import infra_checks

    found = infra_checks.findings("infra/main.bicep", BICEP)
    assert [(f.rule_id, f.line_start) for f in found] == [
        ("BCP005", 2), ("BCP001", 8), ("BCP002", 9), ("BCP003", 10), ("BCP004", 15), ("BCP004", 27)]
    safe = BICEP.replace("true", "false").replace("supportsHttpsTrafficOnly: false", "supportsHttpsTrafficOnly: true")
    safe = safe.replace("'TLS1_0'", "'TLS1_2'").replace("= 'P@ssw0rd!2024'", "").replace("'255.255.255.255'", "'0.0.0.0'")
    safe = safe.replace("sourceAddressPrefix: '*'", "sourceAddressPrefix: '10.0.0.0/8'")
    assert infra_checks.findings("infra/main.bicep", safe) == []


def test_bicep_is_discovered_and_scanned(store, tmp_path):
    from codereview.discovery import discover
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "azure"
    (root / "infra").mkdir(parents=True)
    (root / "infra" / "main.bicep").write_text(BICEP, encoding="utf-8")
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    assert [f.language for f in discover(root) if f.path.endswith(".bicep")] == ["bicep"]
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    assert {"BCP001", "BCP004", "BCP005"} <= {f.rule_id for f in result.findings}


CS_CONTROLLER = """public class UsersController : Controller {
    private readonly UserService _service;
    public IActionResult Find([FromQuery] string q) {
        _service.Lookup(q);
        return Ok();
    }
}
"""
CS_SERVICE = """public class UserService {
    public void Lookup(string name) {
        var cmd = new SqlCommand("SELECT * FROM Users WHERE Name = '" + name + "'", conn);
    }
}
"""


def test_csharp_injected_service_across_files():
    from codereview.dataflow import taint_cross

    found = taint_cross.findings([("Web/UsersController.cs", CS_CONTROLLER, "csharp"),
                                  ("Services/UserService.cs", CS_SERVICE, "csharp")])
    assert [(f.file_path, f.line_start, f.rule_id) for f in found] == [("Web/UsersController.cs", 4, "TAINT-SQL")]


def test_cross_file_in_a_full_scan_for_go_and_java(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "multi"
    for rel, text in (("internal/api/handler.go", GO_HANDLER), ("internal/api/helper.go", GO_HELPER),
                      ("internal/db/users.go", GO_DB), ("internal/run/run.go", GO_RUN),
                      ("src/web/UserController.java", JAVA_CONTROLLER), ("src/service/UserService.java", JAVA_SERVICE),
                      ("src/dao/UserDao.java", JAVA_DAO)):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    spots = {(f.file_path, f.line_start) for f in result.findings if f.rule_id == "TAINT-SQL"}
    assert {("internal/api/handler.go", 11), ("internal/api/handler.go", 12), ("src/web/UserController.java", 9),
            ("src/web/UserController.java", 10)} <= spots


def test_typed_variables_do_not_resolve_to_unrelated_classes():
    from codereview.dataflow import taint_cross

    caller = """public class C {
    private Map<String, UserService> cache;
    public void m(@RequestParam String q) {
        cache.findByName(q);
        helper.findByName(q);
    }
}
"""
    assert taint_cross.findings([("C.java", caller, "java"), ("service/UserService.java", JAVA_SERVICE, "java")]) == []


def test_long_line_secret_is_masked_around_the_match():
    from codereview.analyzers.secrets import secret_findings

    token = SAMPLES["Stripe"]
    line = "var config = {" + "a: 1, " * 500 + f"key: '{token}'" + ", b: 2" * 100 + "};"
    found = secret_findings("bundle.min.js", line)
    assert found and found[0].rule_id == "SEC004" and token[-10:] not in found[0].snippet
    assert len(found[0].snippet) < 400


def test_cross_file_stays_fast_on_a_big_package():
    """第 27 代第 9 輪:300 個 Go 檔案在同一個 package、300 個互相呼叫的 Java 類別。"""
    import time

    from codereview.dataflow import taint_cross

    files = []
    for i in range(300):
        body = "package big\n\n" + "".join(f"func F{i}_{j}(a string) {{\n\tx := a + \"y\"\n\t_ = x\n}}\n\n" for j in range(20))
        body += f"func H{i}(r *http.Request) {{\n\tF{(i + 1) % 300}_1(r.FormValue(\"q\"))\n}}\n"
        files.append((f"big/f{i}.go", body, "go"))
        files.append((f"src/C{i}.java", f"public class C{i} {{\n    private C{(i + 1) % 300} next;\n"
                      f"    public void run(@RequestParam String q) {{\n        next.run(q);\n    }}\n}}\n", "java"))
    started = time.perf_counter()
    assert taint_cross.findings(files) == []
    assert time.perf_counter() - started < 15
