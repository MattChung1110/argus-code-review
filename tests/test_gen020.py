"""第 20 代:記憶體、更多語言的資料流與範圍。"""
from __future__ import annotations


# ---- 第 1 輪:重複的字串共用一份 ----
def test_share_strings_keeps_values_and_shares_objects():
    from codereview.desktop.backend import _share_strings

    rows = [{"risk": "".join(["很", "危險"]), "file_path": "a/" + "b.py", "line_start": 3, "fingerprint": f"f{i}"} for i in range(3)]  # noqa: FLY002 - 故意拼出不同的字串物件
    assert rows[0]["risk"] is not rows[1]["risk"]
    shared = _share_strings(rows)
    assert shared is rows and [r["risk"] for r in rows] == ["很危險"] * 3
    assert rows[0]["risk"] is rows[1]["risk"] is rows[2]["risk"] and rows[0]["file_path"] is rows[2]["file_path"]
    assert rows[0]["fingerprint"] is not rows[1]["fingerprint"] and rows[0]["line_start"] == 3


def test_opening_a_project_shares_rule_texts(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    root.mkdir()
    (root / "a.py").write_text("def f(x):\n    return eval(x)\n\n\ndef g(y):\n    return eval(y)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    same = [d for d in backend._rows if d["rule_id"] == backend._rows[0]["rule_id"]]
    assert len(same) >= 2 and same[0]["suggestion"] is same[1]["suggestion"] and same[0]["file_path"] is same[1]["file_path"]



def _flows(text, language, path):
    from codereview.dataflow.taint_lite import findings

    return [(f.rule_id, f.line_start) for f in findings(path, text, language)]


# ---- 第 2 輪:Ruby(Rails) ----
def test_rails_params_flow_into_sinks():
    text = """class UsersController < ApplicationController
  def search
    name = params[:name]
    @users = User.where("name = '#{name}'")
    system("convert #{params[:file]} out.png")
    render html: "<p>#{name}</p>".html_safe
    redirect_to params[:next]
  end

  def safe
    id = params[:id].to_i
    @user = User.where("id = #{id}")
    @users = User.where(name: params[:name])
    @rows = User.where("name = ?", params[:name])
  end
end
"""
    assert _flows(text, "ruby", "app/controllers/users_controller.rb") == [
        ("TAINT-SQL", 4), ("TAINT-CMD", 5), ("TAINT-XSS", 6), ("TAINT-REDIRECT", 7)]


# ---- 第 3 輪:Kotlin(Spring、Ktor) ----
def test_kotlin_spring_inputs():
    text = """@RestController
class UserController(private val jdbc: JdbcTemplate) {
    @GetMapping("/users")
    fun find(@RequestParam name: String): List<User> {
        val sql = "SELECT * FROM users WHERE name = '$name'"
        return jdbc.query(sql, mapper)
    }

    @GetMapping("/n")
    fun safe(@RequestParam n: String): List<User> {
        val id = n.toInt()
        return jdbc.query("SELECT * FROM users WHERE id = $id", mapper)
    }

    fun run(request: HttpServletRequest) {
        Runtime.getRuntime().exec("ping " + request.getParameter("host"))
    }
}
"""
    assert _flows(text, "kotlin", "UserController.kt") == [("TAINT-SQL", 6), ("TAINT-CMD", 16)]



# ---- 第 4 輪:AndroidManifest.xml 與 Info.plist ----
MANIFEST = """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application android:debuggable="true" android:allowBackup="true" android:usesCleartextTraffic="true">
        <activity android:name=".Main" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>
        <service android:name=".Sync"
                 android:exported="true"/>
        <receiver android:name=".Push" android:exported="true" android:permission="com.example.PUSH"/>
        <provider android:name=".Files" android:exported="false"/>
    </application>
</manifest>
"""


def test_android_manifest_rules():
    from codereview.analyzers.app_config_checks import findings

    found = sorted((f.rule_id, f.line_start) for f in findings("app/src/main/AndroidManifest.xml", MANIFEST))
    assert found == [("MAN001", 2), ("MAN002", 2), ("MAN003", 2), ("MAN004", 9)]


def test_ios_plist_rules_and_test_paths_are_lowered():
    from codereview.analyzers.app_config_checks import findings

    plist = "<plist><dict>\n<key>NSAppTransportSecurity</key>\n<dict>\n<key>NSAllowsArbitraryLoads</key>\n<true/>\n</dict>\n</dict></plist>\n"
    found = findings("ios/App/Info.plist", plist)
    assert [(f.rule_id, f.line_start, f.severity.value) for f in found] == [("PLIST001", 4, "medium")]
    assert findings("ios/Tests/Info.plist", plist)[0].severity.value == "low"
    assert findings("ios/App/Info.plist", plist.replace("<true/>", "<false/>")) == []


# ---- 第 5 輪:Spring 的設定檔 ----
def test_spring_properties_and_yaml():
    from codereview.analyzers.app_config_checks import findings

    props = "management.endpoints.web.exposure.include=*\nserver.error.include-stacktrace=always\nspring.h2.console.enabled=true\n"
    assert [f.rule_id for f in findings("src/main/resources/application.properties", props)] == ["SPR001", "SPR002", "SPR003"]
    yml = """server:
  port: 8080
  error:
    include-message: always
management:
  endpoints:
    web:
      exposure:
        include: "*"
  security:
    enabled: false
"""
    found = [(f.rule_id, f.line_start) for f in findings("src/main/resources/application.yml", yml)]
    assert found == [("SPR002", 4), ("SPR001", 9), ("SPR004", 11)]
    assert findings("application.yml", "management:\n  endpoints:\n    web:\n      exposure:\n        include: health,info\n") == []


def test_scan_checks_app_settings(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "app"
    (root / "app" / "src" / "main").mkdir(parents=True)
    (root / "app" / "src" / "main" / "AndroidManifest.xml").write_text(MANIFEST, encoding="utf-8")
    (root / "application.properties").write_text("spring.h2.console.enabled=true\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    rules = {f.rule_id for f in result.findings}
    assert {"MAN001", "MAN004", "SPR003"} <= rules



# ---- 第 5 輪:Rust(actix-web、axum) ----
def test_rust_web_inputs():
    text = """async fn search(pool: web::Data<PgPool>, info: web::Query<Info>) -> impl Responder {
    let sql = format!("SELECT * FROM users WHERE name = '{}'", info.name);
    let rows = sqlx::query(&sql).fetch_all(pool.get_ref()).await;
    let out = Command::new("sh").arg("-c").arg(&info.cmd).output();
    HttpResponse::Ok().body(format!("<p>{}</p>", info.name))
}

async fn safe(Query(params): Query<HashMap<String, String>>) -> String {
    let id = params["id"].parse::<i64>().unwrap();
    sqlx::query("SELECT * FROM t WHERE id = $1").bind(id);
    std::fs::read_to_string(format!("/srv/{}", params["file"])).unwrap()
}
"""
    assert _flows(text, "rust", "src/main.rs") == [("TAINT-SQL", 3), ("TAINT-XSS", 5), ("TAINT-PATH", 11)]



# ---- 第 6 輪:C、C++ ----
def test_c_inputs_flow_into_commands_and_format_strings():
    text = """#include <stdio.h>
int main(int argc, char **argv) {
    char cmd[256];
    char line[128];
    snprintf(cmd, sizeof cmd, "ping -c 1 %s", argv[1]);
    system(cmd);
    fgets(line, sizeof line, stdin);
    printf(line);
    printf("%s\\n", line);
    int n = atoi(argv[2]);
    char *home = getenv("HOME");
    FILE *f = fopen(home, "r");
    return 0;
}
"""
    assert _flows(text, "c", "main.c") == [("TAINT-CMD", 6), ("TAINT-FMT", 8), ("TAINT-PATH", 12)]



# ---- 第 9 輪:補強 ----
def test_flow_patterns_stay_fast_on_hostile_lines():
    import time

    from codereview.dataflow import taint_lite

    hostile = ["x: " + "a " * 500, "const " * 100 + "a" * 800, "a" * 400 + " " * 400 + "b(", "@A " * 200 + "public " * 200 + "x"]
    start = time.perf_counter()
    for language in {id(v): v for v in taint_lite.LANGUAGES.values()}.values():
        for line in hostile:
            language.assign.match(line)
            if language.function is not None:
                language.function.search(line)
            for _kind, sink in language.sinks:
                sink.search(line)
    assert time.perf_counter() - start < 2


def test_huge_manifest_is_read_quickly():
    import time

    from codereview.analyzers.app_config_checks import findings

    text = "<manifest>\n" + '<activity android:name=".A" android:exported="true">\n</activity>\n' * 3000 + "</manifest>\n"
    start = time.perf_counter()
    assert len(findings("AndroidManifest.xml", text)) == 3000
    assert time.perf_counter() - start < 3
