"""第 21 代:更多語言(Dart、Lua、Perl、Groovy 與 Jenkinsfile、Elixir)。"""
from __future__ import annotations

from pathlib import Path

import pytest


def _rules(path: str, text: str, language: str) -> set[str]:
    from codereview.analyzers.patterns import pattern_findings

    return {f.rule_id for f in pattern_findings(path, text, language)}


# ---- 第 1 輪:Dart(Flutter) ----
@pytest.mark.parametrize("bad,good,rule", [
    ('await db.rawQuery("SELECT * FROM users WHERE name = \'$name\'");', 'await db.rawQuery("SELECT * FROM users WHERE name = ?", [name]);', "PX-SQL-DART"),
    ("client.badCertificateCallback = (cert, host, port) => true;", "client.connectionTimeout = const Duration(seconds: 5);", "PX-TLS-DART"),
    ("final digest = md5.convert(utf8.encode(password));", "final digest = sha256.convert(utf8.encode(data));", "PX-CRYPTO-DART"),
    ("await prefs.setString('auth_token', token);", "await prefs.setString('theme', 'dark');", "PX-WEB-DART"),
    ("await Process.run('sh', ['-c', userCommand]);", "await Process.run('git', ['status']);", "PX-CMD-DART"),
])
def test_dart_patterns(bad, good, rule):
    assert rule in _rules("lib/a.dart", bad, "dart")
    assert rule not in _rules("lib/a.dart", good, "dart")


def test_dart_is_code_and_imports_link():
    from codereview.discovery import CODE_LANGUAGES, UNSUPPORTED_CODE, language_of
    from codereview.parsing.generic_parser import parse_generic_files

    assert language_of(Path("lib/main.dart")) == "dart" and "dart" in CODE_LANGUAGES and ".dart" not in UNSUPPORTED_CODE
    files = [("lib/main.dart", "dart", "import 'package:shop/src/cart.dart';\nimport 'widgets/button.dart';\nimport 'package:flutter/material.dart';\n"),
             ("lib/src/cart.dart", "dart", "class Cart {}\n"), ("lib/widgets/button.dart", "dart", "class Button {}\n")]
    imports = {p.path: p.imports for p in parse_generic_files(files)}
    assert imports["lib/main.dart"] == ["lib.src.cart", "lib.widgets.button"]



# ---- 第 2 輪:Lua ----
@pytest.mark.parametrize("bad,good,rule", [
    ('local rows = db:query("SELECT * FROM users WHERE name = \'" .. name .. "\'")', 'local rows = db:query("SELECT * FROM users WHERE id = 1")', "PX-SQL-LUA"),
    ('os.execute("ping " .. host)', 'os.execute("uptime")', "PX-CMD-LUA"),
    ("local f = io.popen(cmd)", 'local f = io.popen("ls /tmp")', "PX-CMD-LUA"),
    ("local fn = loadstring(body)", 'local fn = loadstring("return 1")', "PX-EVAL-LUA"),
    ("local token = tostring(math.random(1, 1e9))", "local roll = math.random(1, 6)", "PX-RAND-LUA"),
])
def test_lua_patterns(bad, good, rule):
    assert rule in _rules("app/a.lua", bad, "lua")
    assert rule not in _rules("app/a.lua", good, "lua")


def test_lua_require_links_files():
    from codereview.parsing.generic_parser import parse_generic_files

    files = [("src/main.lua", "lua", 'local db = require("app.db")\nlocal util = require "app.util"\nlocal cjson = require("cjson")\n'),
             ("src/app/db.lua", "lua", "return {}\n"), ("src/app/util/init.lua", "lua", "return {}\n")]
    imports = {p.path: p.imports for p in parse_generic_files(files)}
    assert imports["src/main.lua"] == ["src.app.db", "src.app.util.init"]



# ---- 第 3 輪:Perl ----
@pytest.mark.parametrize("bad,good,rule", [
    ('my $sth = $dbh->prepare("SELECT * FROM users WHERE name = \'$name\'");', 'my $sth = $dbh->prepare("SELECT * FROM users WHERE name = ?");', "PX-SQL-PL"),
    ('system("ping -c 1 $host");', "system('ping', '-c', '1', $host);", "PX-CMD-PL"),
    ("my $out = `ls $dir`;", "my $out = `ls /tmp`;", "PX-CMD-PL"),
    ("open(FH, $file);", "open(my $fh, '<', $file) or die;", "PX-CMD-PL"),
    ("my $r = eval $code;", "my $r = eval { risky() };", "PX-EVAL-PL"),
    ("my $obj = thaw($data);", "my $obj = decode_json($data);", "PX-DESER-PL"),
    ("my $ua = LWP::UserAgent->new(ssl_opts => { verify_hostname => 0 });", "my $ua = LWP::UserAgent->new();", "PX-TLS-PL"),
])
def test_perl_patterns(bad, good, rule):
    assert rule in _rules("lib/App.pm", bad, "perl")
    assert rule not in _rules("lib/App.pm", good, "perl")


def test_perl_use_links_modules():
    from codereview.parsing.generic_parser import parse_generic_files

    files = [("bin/app.pl", "perl", "use strict;\nuse App::Db;\nuse JSON::PP;\n"), ("lib/App/Db.pm", "perl", "package App::Db;\n1;\n")]
    imports = {p.path: p.imports for p in parse_generic_files(files)}
    assert imports["bin/app.pl"] == ["lib.App.Db"]



# ---- 第 4 輪:Groovy 與 Jenkinsfile ----
@pytest.mark.parametrize("bad,good,rule", [
    ('sh "git checkout ${params.BRANCH}"', "sh 'git checkout \"$BRANCH\"'", "PX-CMD-GROOVY"),
    ('sh "echo Building ${env.CHANGE_TITLE}"', 'sh "echo Building ${env.BUILD_NUMBER}"', "PX-CMD-GROOVY"),
    ('def out = "ls ${dir}".execute()', "def out = ['ls', dir].execute()", "PX-CMD-GROOVY"),
    ("def result = Eval.me(expression)", "def result = Integer.parseInt(expression)", "PX-EVAL-GROOVY"),
    ('echo "token is ${env.API_TOKEN}"', 'echo "build ${env.BUILD_NUMBER}"', "PX-LOG-GROOVY"),
    ('maven { url "http://repo.example.com/maven" }', 'maven { url "https://repo.example.com/maven" }', "PX-WEB-GROOVY"),
])
def test_groovy_and_jenkinsfile_patterns(bad, good, rule):
    assert rule in _rules("Jenkinsfile", bad, "groovy")
    assert rule not in _rules("Jenkinsfile", good, "groovy")


def test_jenkinsfile_is_groovy():
    from codereview.discovery import language_of

    for name in ("Jenkinsfile", "Jenkinsfile.release", "deploy.jenkinsfile", "build.gradle", "src/App.groovy"):
        assert language_of(Path(name)) == "groovy", name



# ---- 第 5 輪:Elixir ----
@pytest.mark.parametrize("bad,good,rule", [
    ("{result, _} = Code.eval_string(params[\"expr\"])", "result = Jason.decode!(params[\"json\"])", "PX-EVAL-EX"),
    ("key = String.to_atom(params[\"sort\"])", "key = String.to_existing_atom(params[\"sort\"])", "PX-EVAL-EX"),
    ('Repo.query!("SELECT * FROM users WHERE name = \'#{name}\'")', 'Repo.query!("SELECT * FROM users WHERE name = $1", [name])', "PX-SQL-EX"),
    ('System.cmd("sh", ["-c", command])', 'System.cmd("git", ["status"])', "PX-CMD-EX"),
    ("term = :erlang.binary_to_term(body)", "term = :erlang.binary_to_term(body, [:safe])", "PX-DESER-EX"),
    ("<%= raw @comment.body %>", "<%= @comment.body %>", "PX-WEB-EX"),
])
def test_elixir_patterns(bad, good, rule):
    assert rule in _rules("lib/app/web.ex", bad, "elixir")
    assert rule not in _rules("lib/app/web.ex", good, "elixir")


def test_elixir_aliases_link_modules():
    from codereview.parsing.generic_parser import parse_generic_files

    files = [("lib/app/web.ex", "elixir", "defmodule App.Web do\n  alias App.Repo\n  import Ecto.Query\nend\n"),
             ("lib/app/repo.ex", "elixir", "defmodule App.Repo do\nend\n")]
    imports = {p.path: p.imports for p in parse_generic_files(files)}
    assert imports["lib/app/web.ex"] == ["lib.app.repo"]



# ---- 第 6 輪:Scala(Play)與 Swift(Vapor)的資料流 ----
def _flows(text, language, path):
    from codereview.dataflow.taint_lite import findings

    return [(f.rule_id, f.line_start) for f in findings(path, text, language)]


def test_scala_play_inputs():
    text = """class Users @Inject()(db: Database) extends Controller {
  def find = Action { request =>
    val name = request.getQueryString("name").getOrElse("")
    val rows = SQL(s"SELECT * FROM users WHERE name = '$name'").as(parser.*)
    Redirect(request.getQueryString("next").get)
  }
  def safe = Action { request =>
    val n = request.getQueryString("n").get.toInt
    SQL(s"SELECT * FROM t WHERE id = $n")
  }
}
"""
    assert _flows(text, "scala", "app/controllers/Users.scala") == [("TAINT-SQL", 4), ("TAINT-REDIRECT", 5)]


def test_swift_vapor_inputs():
    text = """func search(req: Request) throws -> EventLoopFuture<[User]> {
    let name = try req.query.get(String.self, at: "name")
    return sql.raw("SELECT * FROM users WHERE name = '\\(name)'").all()
}
func page(req: Request) -> Response {
    let target = try req.query.get(String.self, at: "next")
    return req.redirect(to: target)
}
"""
    assert _flows(text, "swift", "Sources/App/routes.swift") == [("TAINT-SQL", 3), ("TAINT-REDIRECT", 7)]



# ---- 第 9 輪:補強 ----
def test_every_source_file_compiles():
    """第 4 輪一句 AI 重點裡有沒跳脫的引號,整個檔案無法匯入,直到程式碼檢查才發現:每個檔案都要編譯得過。"""
    import py_compile

    root = Path(__file__).resolve().parents[1] / "src" / "codereview"
    for path in root.rglob("*.py"):
        py_compile.compile(str(path), doraise=True, cfile=None)


def test_language_focus_has_every_code_language():
    from codereview.ai.language_focus import FOCUS
    from codereview.discovery import CODE_LANGUAGES

    missing = [lang for lang in CODE_LANGUAGES if lang not in FOCUS and lang not in ("typescript", "cpp")]
    assert missing == []


def test_pattern_rules_stay_fast_on_hostile_lines():
    import time

    from codereview.analyzers.patterns import _COMPILED

    hostile = ["\"" + "SELECT " * 150 + "x\" .. ", "sh \"" + "${a}" * 300, "`" + "$x " * 300, "#" + "{" * 400, "a" * 900]
    start = time.perf_counter()
    for _topic, _languages, _severity, pattern in _COMPILED:
        for line in hostile:
            pattern.search(line)
    assert time.perf_counter() - start < 3
