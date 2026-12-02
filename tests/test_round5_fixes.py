"""第 3 輪交回之後接著改的第二批(第 3 輪修改包裡的 T011、T026、T027、T035、T039、T040)。"""
from __future__ import annotations

from codereview.ai import keystore
from codereview.analyzers import deep_checks, logic_checks, more_checks, patterns

NESTED = (
    "import re\n"
    "TOP = re.compile('(a+)+$')\n"
    "\n"
    "def outer(items):\n"
    "    def inner(values):\n"
    "        for i in range(len(values) + 1):\n"
    "            print(values[i])\n"
    "        return re.match('(b+)+$', values[0])\n"
    "    return inner(items)\n"
)


def test_t026_t027_nested_function_issues_are_reported_once_and_module_level_regex_is_checked():
    found = [f for f in deep_checks.python_findings("m.py", NESTED, "m")[0] if f.rule_id == "REDOS001"]
    assert sorted((f.line_start, f.symbol) for f in found) == [(2, "m"), (8, "m.inner")]


def test_t035_logic_checks_do_not_repeat_nested_function_issues():
    found = logic_checks.logic_findings("m.py", NESTED, "m")
    by_line: dict[tuple, int] = {}
    for f in found:
        by_line[(f.rule_id, f.line_start)] = by_line.get((f.rule_id, f.line_start), 0) + 1
    assert by_line and all(count == 1 for count in by_line.values()), by_line


def test_t039_custom_rule_patterns_may_contain_pipes():
    rules, problems = more_checks.parse_custom_rules("R1 | high | eval|exec | 禁止動態執行\nR2 | low | TODO | 還沒做完\n")
    assert problems == []
    ids = [next(str(r[k]) for k in ("id", "rule_id", "code") if k in r) if isinstance(r, dict) else str(r[0]) for r in rules]
    assert len(rules) == 2 and ids[0].endswith("R1") and ids[1].endswith("R2"), ids
    first = rules[0]
    pattern = first["pattern"] if isinstance(first, dict) else first[2]
    message = first["message"] if isinstance(first, dict) else first[3]
    assert getattr(pattern, "pattern", pattern) == "eval|exec" and message == "禁止動態執行"
    assert more_checks.parse_custom_rules("R3 | high | 只有三段\n")[1]


def test_t040_sql_interpolation_rules_depend_on_the_language():
    def hit(line, language):
        return [f.rule_id for f in patterns.pattern_findings("a", line + "\n", language) if "SQL" in f.rule_id]
    assert not hit('@Select("SELECT * FROM users WHERE id = #{id}")', "java")              # MyBatis 的參數化查詢
    assert hit('@Select("SELECT * FROM users WHERE id = ${id}")', "java")
    assert hit('db.execute("SELECT * FROM users WHERE id = #{id}")', "ruby")
    assert not hit('var q = string.Format("SELECT * FROM users WHERE id = {0}", id);', "csharp")
    assert hit('var q = $"SELECT * FROM users WHERE id = {id}";', "csharp")
    assert hit('db.query(`SELECT * FROM users WHERE id = ${id}`)', "javascript")


def test_t011_keystore_exists_means_the_key_can_be_read(tmp_path, monkeypatch):
    path = tmp_path / "key.bin"
    monkeypatch.setattr(keystore, "_path", lambda provider="claude": path)
    monkeypatch.setattr(keystore, "_EXISTS_CACHE", {})
    assert keystore.exists() is False
    path.write_bytes(b"sealed")
    monkeypatch.setattr(keystore, "_crypt", lambda data, protect: (_ for _ in ()).throw(keystore.KeyStoreUnavailable()))
    assert keystore.exists() is False and keystore.load() == ""                            # 檔案在,但解不開
    monkeypatch.setattr(keystore, "_crypt", lambda data, protect: b"placeholder-for-test")
    path.write_bytes(b"sealed-again")                                                      # 檔案變了才重新解
    assert keystore.exists() is True
