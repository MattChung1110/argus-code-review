"""可信度頁對照表的英文:CWE Top 25,與「每種檢測方式抓得到什麼」。

和 coverage.py 的中文一一對應(CWE 以編號對應,能力以順序對應);測試會核對數量與順序。
"""
from __future__ import annotations

CWE_EN: dict[str, tuple[str, str, str]] = {
    "CWE-79": ("Cross-site scripting (XSS)", "Python data flow into HTML templates; JS innerHTML and document.write.",
               "Templates inside front-end frameworks, and values stored then shown later, are not traced."),
    "CWE-89": ("SQL injection", "Python data flow (across functions and files); patterns in other languages; reproducible "
               "on the Test page.", "Raw fragments in ORMs and table names built at run time may be missed."),
    "CWE-352": ("Cross-site request forgery (CSRF)", "Code that turns off CSRF protection.",
                "Whether every form and request carries a token cannot be seen."),
    "CWE-862": ("Missing authorization", "Routes that change data with no identity check while other routes have one (a "
                "guess); in full scans AI checks each external function.",
                "“Is this record theirs” logic is only visible to AI and people. Python only."),
    "CWE-787": ("Out-of-bounds write", "C/C++ memory operations without length checks; fuller with cppcheck installed.",
                "Without cppcheck, only pattern matching."),
    "CWE-22": ("Path traversal", "Python data flow into file paths (including dict dispatch, getattr, module-level queues); "
               "uploaded file names saved as is.", "Python only."),
    "CWE-416": ("Use after free", "No matching check.", "Tracking memory lifetimes needs cppcheck or a dedicated tool."),
    "CWE-125": ("Out-of-bounds read", "Python: off-by-one indexing (LGC001); C/C++ via cppcheck.",
                "Most out-of-bounds reads only show up at run time."),
    "CWE-78": ("OS command injection", "Python data flow; patterns in other languages; reproducible on the Test page.",
               "Other languages do not know where values come from."),
    "CWE-94": ("Code injection", "eval, exec, dynamic loading; Python data flow.",
               "Template engine injection is only found when strings are built directly."),
    "CWE-120": ("Buffer copy without size check", "C/C++ functions such as strcpy, sprintf, gets.",
                "Hand-written copy loops are not found."),
    "CWE-434": ("Unrestricted file upload", "Uploads saved under their original name without an extension check (UPL001).",
                "Only the .save() style is recognised; content checks cannot be seen. Python only."),
    "CWE-476": ("NULL pointer dereference", "With mypy installed, values that may be None; C/C++ via cppcheck.",
                "Python without type hints is not checked."),
    "CWE-121": ("Stack-based buffer overflow", "Same as CWE-120.", "Same as CWE-120."),
    "CWE-502": ("Deserialization of untrusted data", "pickle, yaml.load, marshal and similar; Python data flow.",
                "Custom serialisation formats are not found."),
    "CWE-122": ("Heap-based buffer overflow", "Same as CWE-120.", "Same as CWE-120."),
    "CWE-863": ("Incorrect authorization", "No fixed check.",
                "Whether authorization logic is right depends on requirements; only AI review and people can tell."),
    "CWE-20": ("Improper input validation", "Data flow marks input that reaches a dangerous operation unvalidated; the "
               "behaviour check runs edge values.", "What should be validated depends on requirements; no general rule."),
    "CWE-284": ("Improper access control", "Same as CWE-862; also fully open permissions in config files.",
                "Same as CWE-862."),
    "CWE-200": ("Exposure of sensitive information", "Error details returned to users (EXC002), sensitive data in logs, "
                "hard-coded passwords and keys.", "Extra fields in responses cannot be seen."),
    "CWE-306": ("Missing authentication for critical function", "A reminder when no route in the project has an identity "
                "check (AUTH002, a guess).",
                "Gives false positives when checks live in a gateway or middleware, so it is listed as needs a human look."),
    "CWE-918": ("Server-side request forgery (SSRF)", "Python data flow into URLs to connect to (across functions and "
                "object attributes).", "Python only."),
    "CWE-77": ("Command injection", "Same as CWE-78.", "Same as CWE-78."),
    "CWE-639": ("Authorization bypass through user-controlled key", "No fixed check.",
                "Needs to know which id belongs to whom; AI checks this in full scans."),
    "CWE-770": ("Allocation of resources without limits", "Regular expressions that can hang (REDOS001), database queries "
                "in loops, network calls without timeouts (Bandit).",
                "Design-level limits such as rate limiting or upload size caps cannot be seen."),
}

# 和 coverage.CAPABILITIES 同樣的順序:(能抓到什麼, 即使做了也抓不到的)
CAPABILITIES_EN: list[tuple[str, str]] = [
    ("Dangerous patterns, weak crypto, deployment settings, vulnerable packages",
     "Only known patterns; written differently, they may not be recognised."),
    ("External input reaching dangerous operations (including through other functions and object attributes)",
     "Calls decided at run time, and values passing through queues or databases, are not traced. Python only."),
    ("Hard-coded passwords and keys", "Passwords without a recognisable format are not found."),
    ("Errors that crash on run: syntax, undefined names, type mismatches",
     "Type mismatches need mypy installed; dynamically created names cannot be seen."),
    ("Architecture and database: circular dependencies, overly complex functions, tables without primary keys",
     "Calls between services are not on the graph; the database structure is inferred from code."),
    ("Logic that is visibly wrong: out-of-range indexes, contradictory conditions, dividing by a length without a check",
     "Only a few fixed patterns; most logic errors need the behaviour check and AI. Python only."),
    ("Logic broken by a change: same input, different result than before",
     "Lines the sample data does not reach are not covered (they are listed). Python only."),
    ("Stress test: getting much slower, timing out or crashing as data grows",
     "Only the sample data is scaled; functions whose data comes from databases or files are not tested. Up to 40 "
     "functions per scan. Python only."),
    ("The project's own tests fail", "Must be turned on in project settings; untested code is not covered."),
    ("Problems AI finds by reading code: logic, error handling, concurrency, resources, data consistency",
     "AI misses things and raises false alarms; asking twice about the same code may give different answers."),
    ("Lines changed this time, checked line by line by AI", "Only for files changed this time."),
    ("Problems across files; a second AI challenges findings and drops weak ones",
     "This number is how many findings the second review questioned."),
    ("Branches the fixed sample data cannot reach (AI designs inputs for functions)",
     "Up to 40 functions per scan; AI-designed data may still not reach every branch."),
    ("Whether functions handling external requests check identity and permissions",
     "This is AI judgement, not a rule; the findings count with the AI findings above."),
]

SKIPPED_EN = {
    "tests": "Not run (turn it on in project settings)",
    "behaviour": "Not run (turned off in project settings, or no Python in the project)",
    "ai": "Not run (AI is not set up)",
    None: "Not run (not applicable to this project, or the tool is not installed)",
}
NOT_IN_MODE_EN = "This scan mode does not include this"


def done_text(zh_name_prefix: str, caught: int, behaviour: dict, extra: dict) -> str:
    """有做的那一項,這次的結果(英文)。和 coverage._done_text 同樣的判斷。"""
    if zh_name_prefix.startswith("固定的模擬資料"):
        return f"{behaviour.get('aiFunctions', 0)} function(s) have AI-designed inputs"
    if zh_name_prefix.startswith("這次改過的行"):
        lines = (extra.get("changes") or {}).get("lines") or {}
        return f"{lines.get('changed', 0)} line(s) changed this time, all reviewed by AI" if lines.get("known") else "Done"
    if caught < 0:
        return "Done"
    return f"Found {caught}" if caught else "Done, nothing found"
