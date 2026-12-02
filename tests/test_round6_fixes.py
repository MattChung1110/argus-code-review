"""修改包第 5 輪(ARGUS-R5-202611250157-486188):Argus 指出前幾輪修改裡的漏洞。測試名稱裡的編號是第 5 輪的任務編號。"""
from __future__ import annotations

import pytest

from codereview.ai.redact import mask_secrets
from codereview.analyzers import config_checks, deep_checks, logic_checks, more_checks
from codereview.reports import sbom
from codereview.reports.fixreport import _status_of
from codereview.trial import testdb
from codereview.trust import suppress


def _inject_lines(text):
    return [f.line_start for f in config_checks.config_findings(".github/workflows/ci.yml", text, "actions")
            if f.rule_id == "CFG-GHA-INJECT"]


def test_t010_keys_whose_value_is_executed_are_still_checked():
    text = ("steps:\n"
            "  - uses: actions/github-script@v7\n"
            "    with:\n"
            "      script: ${{ github.event.issue.body }}\n"
            "      title: ${{ github.event.issue.title }}\n"
            "  - uses: docker://alpine\n"
            "    with:\n"
            "      args: ${{ github.head_ref }}\n"
            "      entrypoint: ${{ github.event.comment.body }}\n")
    assert _inject_lines(text) == [4, 8, 9]


def test_t036_unquoted_values_with_hash_are_fully_masked():
    assert mask_secrets("DB_PASSWORD=abcd#efgh123\n") == "DB_PASSWORD=<REDACTED>\n"
    assert mask_secrets("PASSWORD=ab#cdefgh\n") == "PASSWORD=<REDACTED>\n"
    assert mask_secrets("TOKEN=abcdef1234 # 註解\n").startswith("TOKEN=<REDACTED>")


def test_t045_t164_reset_and_verify_routes_are_public_again():
    for name in ("reset_password", "verify_email", "refresh_token", "password_reset", "home", "user_sign_up"):
        assert deep_checks._is_public_route(name), name
    for name in ("update_order_status", "delete_docs", "rebuild_index", "design_upload"):
        assert not deep_checks._is_public_route(name), name


LAMBDAS = (
    "import re\n"
    "check = lambda s: re.match('(a+)+$', s)\n"
    "\n"
    "def outer(values):\n"
    "    mean = lambda items: sum(items) / len(items)\n"
    "    return re.match('(b+)+$', values[0]), mean(values)\n"
)


def test_t046_t054_issues_inside_lambdas_are_still_found():
    redos = sorted(f.line_start for f in deep_checks.python_findings("m.py", LAMBDAS, "m")[0] if f.rule_id == "REDOS001")
    assert redos == [2, 6]
    assert any(f.line_start == 5 for f in logic_checks.logic_findings("m.py", LAMBDAS, "m"))


def test_t055_snake_case_owner_checks_are_recognised():
    for text in ("if not is_owner(doc): abort(403)", "check_member(project)", "current_tenant.id", "doc.owner == me"):
        assert more_checks.OWNER_WORDS.search(text), text
    assert not more_checks.OWNER_WORDS.search("remember = True")


@pytest.mark.parametrize("text", ["not yet fixed", "hasn't been fixed", "wasn't fixed", "還沒有完全修好", "尚未完全修正", "unresolved",
                                  "not a false positive", "並不是一個誤報", "這不算誤報", "未修正", "不接受風險"])
def test_t107_negated_verdicts_with_words_in_between(text):
    assert _status_of(text) not in ("fixed", "false_positive", "accepted_risk"), text


def test_t107_plain_verdicts_still_work():
    assert _status_of("已修正(順便加了測試)") == "fixed" and _status_of("結論是誤報") == "false_positive"
    assert _status_of("fixed, no further changes") == "fixed" and _status_of("接受風險") == "accepted_risk"


def test_t130_phone_columns_are_not_quantities():
    for name in ("phone_num", "mobile_number", "phone_number"):
        assert str(testdb._value("t", {"name": name, "type": "text"}, 0)).startswith("09"), name
    assert not isinstance(testdb._value("t", {"name": "tel_num", "type": "text"}, 0), int)
    assert isinstance(testdb._value("t", {"name": "item_num", "type": "text"}, 0), int)


def test_t142_directive_after_another_comment_on_the_same_line():
    text = ("x = f()  # type: ignore  # argus: ignore[B1] 這裡的值是常數\n"
            "y = 1  # noqa: E501 # argus: ignore[B2] 理由\n"
            'z = "# argus: ignore[B3] 字串裡的範例"\n')
    assert [(d["line"], d["rules"]) for d in suppress.directives(text, "a.py")] == [(1, ["B1"]), (2, ["B2"])]


def test_t207_full_semver_counts_as_pinned(tmp_path):
    import json

    (tmp_path / "package.json").write_text(json.dumps({"dependencies": {
        "a": "1.0.0-alpha-1", "b": "1.2.3-beta.1+build.5", "c": "=1.2.3", "d": "v2.0.0", "e": "^1.2.3", "f": "1.2"}}), encoding="utf-8")
    parts = {c["name"]: c for c in sbom.build(tmp_path)["components"]}
    assert [parts[n].get("version") for n in "abcd"] == ["1.0.0-alpha-1", "1.2.3-beta.1+build.5", "1.2.3", "2.0.0"]
    assert "version" not in parts["e"] and "version" not in parts["f"]


def test_t016_outside_scope_does_not_read_non_regular_files(tmp_path):
    from codereview.discovery import outside_scope

    (tmp_path / "real.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "folder.py").mkdir()                       # 不是一般的檔案
    result = outside_scope(tmp_path, (), [{"path": "real.py", "reason": ""}, {"path": "folder.py", "reason": ""}])
    assert result["real.py"] and result["folder.py"] == ""
