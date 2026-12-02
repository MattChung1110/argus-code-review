"""三組專家五輪討論之後寫成固定規則的檢測方法,以及寫進知識庫的 AI 檢測方法。"""
from __future__ import annotations

from codereview import knowledge
from codereview.ai import reviewer
from codereview.ai.reviewer import CATEGORIES
from codereview.analyzers import config_checks, hygiene, logic_checks


def _rules(text: str, kind: str) -> list[tuple[str, int]]:
    return [(f.rule_id, f.line_start) for f in config_checks.config_findings("deploy/x", text, kind)]


def test_dockerfile_copying_secret_files():
    text = ("FROM python:3.12\nCOPY .env /app/.env\nCOPY .env.example /app/\nADD --chown=app id_rsa /root/.ssh/\n"
            "COPY certs/server.pem /etc/\nCOPY src/ /app\nUSER app\n")
    assert _rules(text, "dockerfile") == [("CFG-DOCKER-COPYSECRET", 2), ("CFG-DOCKER-COPYSECRET", 4), ("CFG-DOCKER-COPYSECRET", 5)]


def test_compose_database_ports_and_inline_secrets():
    text = ("services:\n  db:\n    ports:\n      - \"5432:5432\"\n      - \"127.0.0.1:6379:6379\"\n      - 8080:80\n"
            "      - 0.0.0.0:3306:3306\n    environment:\n      POSTGRES_PASSWORD: hunter22\n      - API_TOKEN=${API_TOKEN}\n"
            "      - DB_PASSWORD=abc12345\n      PASSWORD_FILE: /run/secrets/x\n      SECRET_KEY:\n      LOG_LEVEL: debug\n")
    found = config_checks.config_findings("docker-compose.yml", text, "compose")
    assert [(f.rule_id, f.line_start) for f in found] == [
        ("CFG-COMPOSE-DBPORT", 4), ("CFG-COMPOSE-DBPORT", 7), ("CFG-COMPOSE-SECRET", 9), ("CFG-COMPOSE-SECRET", 11)]
    assert all("hunter22" not in f.snippet and "abc12345" not in f.snippet for f in found)      # 報出來的內容要遮罩


def test_kubernetes_host_path_and_plain_secret_in_env():
    text = ("apiVersion: v1\nkind: Pod\nspec:\n  volumes:\n  - name: d\n    hostPath:\n      path: /\n  containers:\n  - env:\n"
            "    - name: DB_PASSWORD\n      value: hunter22\n    - name: API_TOKEN\n      valueFrom:\n        secretKeyRef: {name: a, key: b}\n"
            "    - name: LOG_LEVEL\n      value: debug\n    resources:\n      limits: {cpu: 1}\n")
    found = config_checks.config_findings("k8s/pod.yaml", text, "kubernetes")
    assert [(f.rule_id, f.line_start) for f in found] == [("CFG-K8S-HOSTPATH", 6), ("CFG-K8S-ENVSECRET", 11)]
    assert "hunter22" not in found[1].snippet


def test_terraform_wildcard_actions_and_inline_keys():
    text = ('provider "aws" {\n  access_key = "AKIA' 'ABCDEFGHIJKLMNOP"\n  secret_key = var.secret\n}\nstatement {\n  actions = ["*"]\n'
            '  resources = ["*"]\n}\n  "Action": "*",\n  actions = ["s3:GetObject"]\n  password = "${var.pw}"\n')
    found = config_checks.config_findings("main.tf", text, "terraform")
    assert [(f.rule_id, f.line_start) for f in found] == [("CFG-TF-KEYS", 2), ("CFG-TF-WILDCARD", 6), ("CFG-TF-WILDCARD", 9)]
    assert "AKIA" not in found[0].snippet


def test_sql_migration_not_null_without_default_and_drop_column():
    sql = ("ALTER TABLE users ADD COLUMN age INTEGER NOT NULL;\nALTER TABLE users ADD COLUMN nick TEXT NOT NULL DEFAULT '';\n"
           "ALTER TABLE users ADD COLUMN x INT;\nALTER TABLE users DROP COLUMN legacy;\n"
           "ALTER TABLE t ADD CONSTRAINT c CHECK (a IS NOT NULL);\nALTER TABLE t ADD a INT NOT NULL, ADD b INT NULL;\n"
           "ALTER TABLE t ADD COLUMN id2 BIGINT GENERATED ALWAYS AS IDENTITY NOT NULL;\n")
    assert [(f.rule_id, f.line_start) for f in hygiene.sql_file_findings("migrations/002.sql", sql)] == [
        ("DB009", 1), ("DB010", 4), ("DB009", 6)]


def test_wall_clock_used_to_measure_elapsed_time():
    code = ("import time\n\ndef f():\n    start = time.time()\n    work()\n    return time.time() - start\n\n"
            "def g(deadline):\n    return deadline - time.time()\n\n"                          # 和期限比:不是量時間長度
            "def h():\n    a = time.monotonic()\n    return time.monotonic() - a\n\n"
            "def k():\n    t0 = time.time()\n    t1 = time.time()\n    return t1 - t0\n\n"
            "def stamp():\n    return time.time() - 3600\n")                                  # 一小時前的時間點
    found = [(f.rule_id, f.line_start, f.symbol) for f in logic_checks.logic_findings("a.py", code, "a") if f.rule_id == "LGC007"]
    assert found == [("LGC007", 6, "a.f"), ("LGC007", 18, "a.k")]


def test_new_ai_methods_are_complete_and_in_the_prompt(tmp_path):
    data = knowledge.builtin()
    new = [m for m in data["methods"] if 116 <= int(m["id"].rsplit("-", 1)[1]) <= 135]
    assert len(new) == 20 and len({m["title"] for m in data["methods"]}) == len(data["methods"])
    for method in new:
        assert method["status"] == "adopted" and method["category"] in CATEGORIES and method["proposed_by"].startswith("A 組")
        assert len(method["how"]) > 30 and len(method["skip"]) > 15 and method["bad"] and method["good"] and "輪" in method["review"]
    prompt = reviewer.system_prompt()
    assert all(f"[{m['id']}]" in prompt for m in new) and len(prompt) < 12000                 # 提示不能無限長
    late = [r for r in data["rejected"] if r["round"] in (4, 5)]
    assert len(late) >= 5 and len(data["rejected"]) >= 37
