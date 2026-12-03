"""第 38 代 R3-1:大專案的誤報。

1. TAINT-SSRF:名叫 request 的區域變數(urllib.request.Request(固定的網址))被當成 Flask 的 request。
2. sys.argv:桌面程式、命令列工具的參數是執行程式的人自己打的,只算低。
3. TAINT-CMD:Popen([sys.executable, '-c', 'pass']) 全是常數,不報。
4. B324:當指紋用的 md5、sha1 不算嚴重;截短的 hexdigest、usedforsecurity=False 不報;密碼照報。
"""
from __future__ import annotations

import json
from pathlib import Path

from codereview.analyzers.bandit_adapter import parse_bandit, weak_hash_severity
from codereview.dataflow.taint import analyze_python
from codereview.models import Severity


def _found(code: str, name: str = "m") -> list[tuple[str, str]]:
    _flows, findings = analyze_python(f"{name}.py", code, name)
    return [(f.rule_id, f.severity.value) for f in findings]


# ---- 1. request 要真的是網站框架的請求 ----

def test_local_variable_named_request_is_not_the_flask_request():
    code = ("import urllib.request\n\n\ndef ping():\n"
            "    request = urllib.request.Request('https://example.com/health', headers={'A': 'b'})\n"
            "    with urllib.request.urlopen(request, timeout=3) as resp:\n        return resp.read()\n")
    assert _found(code) == []


def test_request_imported_from_urllib_is_not_a_source():
    code = ("from urllib import request\n\n\ndef ping():\n"
            "    return request.urlopen(request.Request('https://example.com')).read()\n")
    assert _found(code) == []


def test_request_parameter_without_a_web_framework_is_not_a_source():
    code = ("from urllib.request import Request, urlopen\n\n\ndef send(request):\n    return urlopen(request).read()\n\n\n"
            "def go():\n    return send(Request('https://example.com'))\n")
    assert _found(code) == []
    qt = ("from PySide6.QtNetwork import QNetworkRequest\nfrom urllib.request import urlopen\n\n\n"
          "def send(request):\n    return urlopen(request.url().toString()).read()\n")
    assert _found(qt) == []


def test_module_level_request_variable_is_not_a_source():
    code = ("import urllib.request\n\nrequest = urllib.request.Request('https://example.com')\n\n\n"
            "def go():\n    return urllib.request.urlopen(request).read()\n")
    assert _found(code) == []


def test_real_flask_request_into_requests_get_is_still_reported():
    code = ("import requests\nfrom flask import request\n\n\ndef proxy():\n"
            "    return requests.get(request.args.get('url')).text\n")
    assert _found(code) == [("TAINT-SSRF", "medium")]


def test_flask_request_into_os_system_is_still_critical():
    code = "import os\nfrom flask import request\n\n\ndef run():\n    os.system('ls ' + request.args['d'])\n"
    assert _found(code) == [("TAINT-CMD", "critical")]


def test_django_view_request_parameter_is_still_a_source():
    code = ("import os\nfrom django.http import HttpResponse\n\n\ndef view(request):\n"
            "    os.system('ls ' + request.GET['d'])\n    return HttpResponse('ok')\n")
    assert _found(code) == [("TAINT-CMD", "critical")]


def test_starlette_request_parameter_into_urlopen_is_still_reported():
    code = ("from urllib.request import urlopen\nfrom starlette.requests import Request\n\n\n"
            "async def fetch(request: Request):\n    return urlopen(request.query_params['url']).read()\n")
    assert _found(code) == [("TAINT-SSRF", "medium")]


def test_flask_request_imported_inside_the_function_is_still_a_source():
    code = "import os\n\n\ndef run():\n    from flask import request\n    os.system('ls ' + request.args['d'])\n"
    assert _found(code) == [("TAINT-CMD", "critical")]


def test_request_parameter_in_a_snippet_without_imports_is_still_a_source():
    code = "def a(request):\n    return open(request.args['f'])\n"
    assert _found(code) == [("TAINT-PATH", "high")]


def test_unbound_request_from_a_star_import_is_still_a_source():
    code = "import os\nfrom flask import *\n\n\ndef run():\n    os.system('ls ' + request.args['d'])\n"
    assert _found(code) == [("TAINT-CMD", "critical")]


# ---- 2. sys.argv ----

def test_argv_to_open_in_a_desktop_main_is_low():
    code = "import sys\n\n\ndef main():\n    path = sys.argv[1]\n    return open(path).read()\n"
    _flows, findings = analyze_python("main.py", code, "main")
    assert [(f.rule_id, f.severity) for f in findings] == [("TAINT-PATH", Severity.LOW)]
    assert "命令列參數" in findings[0].risk and "路徑穿越" in findings[0].risk


def test_argv_through_python_dash_c_is_still_listed_but_low():
    code = "import subprocess\nimport sys\n\n\ndef run():\n    subprocess.run([sys.executable, '-c', sys.argv[1]])\n"
    assert _found(code) == [("TAINT-CMD", "low")]


def test_argv_passed_to_another_function_is_low():
    code = ("import os\nimport sys\n\n\ndef remove(name):\n    os.system('rm ' + name)\n\n\n"
            "def main():\n    remove(sys.argv[1])\n")
    assert _found(code) == [("TAINT-CMD", "low")]


def test_web_input_wins_over_argv_on_the_same_sink():
    code = ("import os\nimport sys\nfrom flask import request\n\n\ndef run():\n"
            "    os.system(sys.argv[1] + request.args['d'])\n")
    assert _found(code) == [("TAINT-CMD", "critical")]


def test_local_note_has_english():
    from codereview.dataflow.taint import LOCAL_NOTE
    from codereview.desktop.paragraphs_en import PARAGRAPHS

    assert LOCAL_NOTE in PARAGRAPHS


# ---- 3. 常數的 Popen ----

def test_popen_of_constants_and_sys_executable_is_clean():
    code = ("import subprocess\nimport sys\n\n\ndef probe():\n"
            "    subprocess.Popen([sys.executable, '-c', 'pass'])\n"
            "    subprocess.run([sys.executable, '-m', 'pip', '--version'], check=False)\n")
    assert _found(code) == []


def test_restoring_sys_argv_does_not_taint_sys_executable():
    """大專案的真實寫法:測試先換掉 sys.argv、finally 再還原,之後的 Popen([sys.executable, '-c', ...]) 被報成嚴重。"""
    code = ("import subprocess\nimport sys\n\n\ndef test_handover():\n"
            "    saved = sys.argv\n    sys.argv = ['launcher.py']\n    try:\n        pass\n"
            "    finally:\n        sys.argv = saved\n"
            "    code = 'import time;time.sleep(1)'\n"
            "    child = subprocess.Popen([sys.executable, '-c', code])\n"
            "    other = subprocess.Popen([sys.executable, '-c', 'pass'])\n    return child, other\n")
    assert _found(code) == []


def test_flask_g_attribute_still_carries_the_request():
    code = ("import os\nfrom flask import g, request\n\n\ndef run():\n    g.cmd = request.args['c']\n"
            "    os.system(g.cmd)\n")
    assert _found(code) == [("TAINT-CMD", "critical")]


def test_popen_of_a_constant_list_in_a_variable_is_clean():
    code = ("import subprocess\nimport sys\n\n\ndef probe():\n    cmd = [sys.executable, '-c', 'pass']\n"
            "    return subprocess.Popen(cmd)\n")
    assert _found(code) == []


# ---- 4. B324 ----

def test_weak_hash_severity_by_use():
    assert weak_hash_severity("digest = hashlib.md5(password.encode()).hexdigest()") == Severity.HIGH
    assert weak_hash_severity("sig = hashlib.sha1(secret + body).hexdigest()") == Severity.HIGH
    assert weak_hash_severity("key = hashlib.sha1(path.encode()).hexdigest()[:12]") is None
    assert weak_hash_severity("cache_key = hashlib.md5(url.encode()).hexdigest()") is None
    assert weak_hash_severity("h = hashlib.md5(data, usedforsecurity=False)") is None
    assert weak_hash_severity("h = hashlib.md5(data).hexdigest()") == Severity.MEDIUM
    # 截短但跟權杖有關:照報
    assert weak_hash_severity("token = hashlib.md5(user.encode()).hexdigest()[:16]") == Severity.HIGH


def _bandit_output(tmp_path: Path, code: str) -> str:
    (tmp_path / "m.py").write_text(code, encoding="utf-8")
    results = []
    for number, line in enumerate(code.splitlines(), 1):
        if "hashlib." in line:
            results.append({"test_id": "B324", "issue_severity": "HIGH", "issue_confidence": "HIGH",
                            "issue_text": "Use of weak MD4, MD5, or SHA1 hash for security.", "filename": "./m.py",
                            "line_number": number, "line_range": [number], "issue_cwe": {"id": 327}})
    return json.dumps({"results": results})


def test_bandit_b324_is_never_critical_and_fingerprints_are_dropped(tmp_path):
    code = ("import hashlib\n\n\n"
            "def stamp(path):\n    return hashlib.sha1(path.encode()).hexdigest()[:10]\n\n\n"
            "def store(password):\n    return hashlib.md5(password.encode()).hexdigest()\n\n\n"
            "def plain(data):\n    return hashlib.md5(data).hexdigest()\n")
    found = parse_bandit(_bandit_output(tmp_path, code), tmp_path)
    assert [(f.line_start, f.severity) for f in found] == [(9, Severity.HIGH), (13, Severity.MEDIUM)]


def test_other_bandit_rules_keep_their_mapping(tmp_path):
    output = json.dumps({"results": [{"test_id": "B602", "issue_severity": "HIGH", "issue_confidence": "HIGH",
                                      "issue_text": "shell=True", "filename": "./x.py", "line_number": 3}]})
    assert parse_bandit(output, tmp_path)[0].severity == Severity.CRITICAL
