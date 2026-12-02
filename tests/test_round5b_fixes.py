"""第 3 輪交回之後接著改的第三批(第 3 輪修改包裡的 T016、T017、T034、T038、T081、T082)。"""
from __future__ import annotations

from codereview.analyzers import change_checks, ci_checks, deep_checks, more_checks
from codereview.graph import units


def test_t034_public_route_words_must_be_whole_words():
    for name in ("login", "health_check", "ping", "oauth_callback", "status", "get_status", "sign_up", "webhook_stripe"):
        assert deep_checks._is_public_route(name), name
    for name in ("create_shipping_address", "update_order_status", "delete_docs", "schedule_delivery", "shopping_cart",
                 "revoke_token", "rebuild_index"):
        assert not deep_checks._is_public_route(name), name


ROUTE = (
    "from flask_login import login_required\n\n"
    "@app.route('/users/<user_id>')\n"
    "@login_required\n"
    "def show_user(user_id):\n"
    "    remember = True\n"
    "{body}"
    "    return User.query.get(user_id).email\n"
)


def _idor(body):
    return [f for f in more_checks.python_findings("api.py", ROUTE.format(body=body), "api") if f.rule_id == "AUTH003"]


def test_t038_id_parameter_name_does_not_count_as_an_owner_check():
    assert _idor("")                                                   # 只用了 user_id,沒有確認是不是本人
    assert not _idor("    if str(current_user.id) != user_id:\n        abort(403)\n")


def test_t016_removed_raise_is_reported_in_uneven_replace_blocks():
    old = "def f(x):\n    if x < 0:\n        raise ValueError(x)\n    return x\n"
    new = "def f(x):\n    if x <= 0:\n        log(x)\n        x = 0\n    return x\n"
    kinds = [c["kind"] for c in change_checks.risky_changes(old, new)]
    assert "swallowed" in kinds
    kept = "def f(x):\n    if x <= 0:\n        log(x)\n        raise ValueError(x)\n    return x\n"
    assert "swallowed" not in [c["kind"] for c in change_checks.risky_changes(old, kept)]


def test_t017_network_guard_covers_connect_ex_and_sendto():
    import socket

    saved = (socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto)
    guard = ci_checks.GUARD
    start = guard.index("_connect = socket.socket.connect")
    scope = {"socket": socket}
    try:
        exec(compile(guard[start:], "guard", "exec"), scope)           # 只執行網路那一段
        tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            for call in (lambda: tcp.connect_ex(("203.0.113.9", 9)), lambda: udp.sendto(b"x", ("203.0.113.9", 9)),
                         lambda: tcp.connect(("203.0.113.9", 9))):
                try:
                    call()
                except ConnectionRefusedError as exc:
                    assert "程式碼檢測" in str(exc)
                else:
                    raise AssertionError("對外的連線沒有被擋下來")
        finally:
            tcp.close()
            udp.close()
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto = saved


def test_t081_t082_units_skip_package_folders_and_keep_a_real_root_unit(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname='api'\n", encoding="utf-8")
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "package.json").write_text('{"dependencies": {"react": "18.2.0"}}', encoding="utf-8")
    deep = tmp_path / "web" / "node_modules" / "left-pad"
    deep.mkdir(parents=True)
    (deep / "package.json").write_text("{}", encoding="utf-8")
    found = units.detect(tmp_path, [], {"web/package.json": '{"dependencies": {"react": "18.2.0"}}'})
    assert [u["path"] for u in found["units"]] == ["(專案根目錄)", "web"]
    assert found["style"] == "frontend_backend", found["style"]         # 根目錄的後端也算一個單位

    only_docker = tmp_path / "other"
    (only_docker / "svc").mkdir(parents=True)
    (only_docker / "Dockerfile").write_text("FROM a\n", encoding="utf-8")
    (only_docker / "svc" / "go.mod").write_text("module svc\n", encoding="utf-8")
    assert units.detect(only_docker, [], {})["style"] != "multi_service"   # 根目錄只有容器檔:不另外算
