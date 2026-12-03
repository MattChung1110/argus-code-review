"""檢測協調器:把各模組依序串起來。命令列與桌面介面都只呼叫 run_scan。

模式:quick(只跑規則與結構分析)、standard(加上 AI 單檔審查)、deep(再加跨檔案上下文與反方審查)。
"""
from __future__ import annotations

import hashlib
from difflib import SequenceMatcher

import importlib.util
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from codereview import gitinfo
from codereview.ai import extras
from codereview.ai.providers import AIProvider, Usage
from codereview.ai.reviewer import AIReviewer
from codereview.analyzers import config_checks, external, extra_checks, hygiene, more_tools, patterns
from codereview.analyzers.external import TOOL_LABELS
from codereview.analyzers.bandit_adapter import run_bandit
from codereview.analyzers.base import Ahead, Runner, cached, run_tool, tool_workers, tree_state
from codereview import memory
from codereview.cancel import check as check_cancel
from codereview.analyzers.complexity import complexity_findings, max_complexity
from codereview.analyzers.ruff_adapter import run_ruff
from codereview.analyzers.injection_checks import injection_findings
from codereview.analyzers.secrets import secret_findings
from codereview.dataflow import taint
from codereview.dbschema import extract as dbschema
from codereview.checks.traits import config_kinds, project_traits
from codereview.discovery import CODE_LANGUAGES, discover_report, outside_scope, read_text
from codereview.findings.diff import DiffResult, compare
from codereview.findings.gate import normalize as normalize_gate
from codereview.findings.scoring import score_breakdown
from codereview.graph import units
from codereview.analyzers import change_checks, ci_checks, deep_checks, logic_checks, more_checks, own_guards, scale_checks
from codereview.analyzers import app_config_checks, history_secrets, infra_checks, insecure_defaults, notebook_checks
from codereview.analyzers import own_guards_js, package_checks, template_checks
from codereview.ai import guidelines as project_guidelines
from codereview.analyzers import pool as file_pool
from codereview.analyzers import prod_checks
from codereview.trust import change_risk, noise, suppress
from codereview.storage import snapshots
from codereview.desktop import symbols as file_symbols
from codereview.trust import behaviour as behaviour_check
from codereview.trust import reach as reach_check
from codereview.trust import stress as stress_check
from codereview.trust import feedback, provenance, selfcheck, tiers
from codereview.findings.enrich import dedupe, enrich
from codereview.findings.merge import fingerprints_of, mark_of, merge as merge_same_line
from codereview.findings.gate import evaluate as evaluate_gate
from codereview.findings.scoring import counted, health_score, module_risk
from codereview.graph.architecture import build_module_graph, cycle_findings, find_cycles, to_cytoscape
from codereview.models import Finding, Severity
from codereview.parsing.generic_parser import SUPPORTED, parse_generic_files
from codereview.dataflow import taint_lite
from codereview.parsing.python_parser import ParsedFile, parse_python
from codereview.readonly import snapshot, verify_unchanged
from codereview.storage.db import Store
from codereview.lazy import lazy_module

nx = lazy_module("networkx")     # 開程式時不先匯入(要零點四秒以上),第一次用到才匯入

# 五種檢測方式,後面的包含前面的:
#   quick     快速:規則、結構、資料流、資料庫。只讀檔案,不執行任何程式,不用 AI。
#   dynamic   實測:快速的全部,加上實際執行(行為基準;專案設定有打開的話再加專案自己的測試)。不用 AI。
#   standard  標準:實測的全部,加上 AI 逐檔審查,並請 AI 逐行看這次改過的行。
#   deep      深度:標準的全部,AI 另外看跨檔案的關係,並由第二個 AI 反方審查。
#   full      完整:深度的全部,AI 另外替函式設計模擬資料(讓行為比對走到更多分支)、檢查對外函式的身分與權限。
MODES = ("quick", "dynamic", "standard", "deep", "full")
MODE_LABELS = {"quick": "快速", "dynamic": "實測", "standard": "標準", "deep": "深度", "full": "完整"}
AI_MODES = ("standard", "deep", "full")
DEEP_MODES = ("deep", "full")
STAGES = ["探索檔案", "解析程式", "建立架構圖", "規則引擎檢測", "資料流與資料庫分析", "AI 審查", "比較差異", "儲存結果"]
LANGUAGE_LABELS = {"python": "Python", "javascript": "JavaScript", "typescript": "TypeScript", "java": "Java",
                   "csharp": "C#", "go": "Go", "sql": "SQL", "c": "C", "cpp": "C++", "php": "PHP", "ruby": "Ruby",
                   "dockerfile": "Dockerfile", "yaml": "YAML", "terraform": "Terraform", "env": ".env",
                   "kotlin": "Kotlin", "swift": "Swift", "rust": "Rust", "scala": "Scala", "shell": "Shell",
                   "powershell": "PowerShell", "notebook": "Jupyter notebook", "elixir": "Elixir", "groovy": "Groovy", "perl": "Perl", "lua": "Lua", "dart": "Dart",
                   "vue": "Vue", "svelte": "Svelte", "html": "HTML", "manifest": "AndroidManifest.xml",
                   "plist": "Info.plist", "properties": ".properties", "nginx": "Nginx", "apache": "Apache", "bicep": "Bicep"}
STALE_AFTER = 3
MAX_FLOWS = 4000


@dataclass
class ScanOptions:
    cost_cap_usd: float = 0.0          # 0 表示不設上限
    adversarial: bool = True           # deep 模式是否做反方審查
    excludes: tuple[str, ...] = ()     # 專案設定裡額外排除的資料夾
    ai_excludes: tuple[str, ...] = ()  # 不送給 AI 的路徑(資料夾、檔案或萬用字元);規則引擎仍然會檢查
    custom_rules: tuple = ()           # 專案自己定義的規則:({"id", "severity", "pattern", "message"}, ...)
    disabled_rules: tuple = ()         # 這個專案停用的規則:({"rule": 代號, "reason": 理由}, ...)
    noise_filter: bool = True          # 常見誤報類別預篩成「僅供參考」(trust/noise.py;第 2 代)
    noise_disabled: tuple = ()         # 這個專案關掉的誤報類別(noise.RULES 的 key)
    gate_policy: dict = field(default_factory=dict)   # 品質門檻的設定(見 findings/gate.py)
    run_tests: bool = False            # 在副本上執行專案自己的測試(會執行專案的程式,所以要另外打開)
    test_command: str = ""             # 自訂的測試指令(例如 npm test);空的話用 pytest
    test_python: str = ""              # 用哪個 Python 跑 pytest(專案自己的虛擬環境);空的話用這套工具的
    ai_inputs: int = 40                # 深度檢測時,一次最多請 AI 替幾個函式設計模擬資料(0 表示不做)
    ai_only: tuple[str, ...] = ()      # only these paths go to the AI (seeded test: review just the planted files)
    behaviour_budget: float = 0.0      # seconds allowed for the behaviour baseline; 0 = the default
    behaviour: bool = False            # 建立並比對行為基準(在副本上、隔離的環境裡執行函式;見 trust/behaviour.py)
    stress: bool = True                # 有做行為基準時,一起做壓力測試(見 trust/stress.py)
    stress_budget: float = 0.0         # 壓力測試最多花幾秒;0 = 預設
    ai_parallel: int = 1               # AI 審查同時送出幾個檔案;1 是一個一個送(預設)
    ai_language: str = "zh_TW"         # AI 寫問題與摘要用的語言(跟著介面):zh_TW、zh_CN、en
    scope_paths: tuple[str, ...] = ()  # 按模組檢測:這次要檢查的檔案(空的表示全專案)
    skip_clean: bool = False           # 略過已經沒問題、也沒有改過的檔案(條件見 plan_scope)
    keep_related: bool = True          # 略過時,有改過的模組的相關模組(它匯入的、匯入它的)整個不略過
    history_secrets: bool = False      # 第 18 代的突變,第 25 代轉正:git 歷史裡已經刪掉的金鑰(畫面預設開)
    severity_overrides: tuple = ()     # 第 24 代:.argus.toml 調整的嚴重度:((規則或前綴, 等級), ...)
    config_notes: tuple = ()           # 第 24 代:.argus.toml 寫錯的地方(寫進檢測紀錄)
    scope_label: str = ""              # 範圍的名稱(寫進紀錄):空的是「按模組檢測」;只檢查異動時是「只檢查異動」


@dataclass
class ScanResult:
    scan_id: int
    findings: list[Finding]
    health: float
    diff: DiffResult | None
    changed_files: list[str]
    usage: Usage
    file_count: int
    loc: int
    cycles: list[list[str]]
    gate: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)


def _parse_error(p: ParsedFile) -> Finding:
    return Finding(rule_id="PARSE001", source="parser", category="bug", severity=Severity.HIGH,
                   title="無法解析的 Python 檔案", message=p.error,
                   risk="語法錯誤的檔案在執行或匯入時會直接失敗。", suggestion="修正語法錯誤。",
                   file_path=p.path, line_start=1, line_end=1)


def _withheld(path: str, patterns: tuple[str, ...]) -> bool:
    """這個檔案是不是在「不送給 AI」的名單裡。可以寫資料夾(app/secrets)、檔案、或萬用字元(*.pem、**/billing/*)。"""
    import fnmatch

    for raw in patterns:
        pattern = raw.strip().strip("/")
        if not pattern:
            continue
        if path == pattern or path.startswith(pattern + "/") or fnmatch.fnmatch(path, pattern) \
                or fnmatch.fnmatch(path.rsplit("/", 1)[-1], pattern):
            return True
    return False


def _leaves_machine(provider) -> bool:
    """程式碼會不會離開這台電腦:依實際的目的地判斷。Ollama 可以設定成連到別台主機(OLLAMA_HOST)。"""
    if getattr(provider, "base_url", ""):           # 第 32 代:OpenAI 相容的服務(LM Studio 這類在本機的不算離開)
        from codereview.ai.catalog import is_local

        return not is_local(provider.base_url)
    if provider.name != "ollama":
        return True
    from urllib.parse import urlparse

    host = getattr(provider, "host", "") or ""
    name = (urlparse(host if "//" in host else f"//{host}").hostname or "").lower()
    if not name or name == "localhost":
        return False
    import ipaddress

    try:                                             # 127.example.com 是網域、可以指到任何地方:只有真的 IP 才看是不是本機
        return not ipaddress.ip_address(name).is_loopback
    except ValueError:
        return True


def _destination(provider) -> str:
    """程式碼送到哪裡(給人看的說明)。"""
    if provider.name == "claude":
        return "Anthropic 的雲端服務(程式碼會離開這台電腦)"
    if provider.name == "ollama":
        host = getattr(provider, "host", "") or ""
        if _leaves_machine(provider):
            return f"另一台電腦上的 Ollama({host}),程式碼會離開這台電腦"
        return f"這台電腦上的 Ollama({host or '本機'}),程式碼不會離開這台電腦"
    base = getattr(provider, "base_url", "")
    if base:                                        # 第 32 代:OpenAI 相容的服務(OpenAI、Gemini、自訂…)
        from codereview.ai.catalog import is_local

        return f"這台電腦上的 {provider.name}({base}),程式碼不會離開這台電腦" if is_local(base) \
            else f"{provider.name}({base}),程式碼會離開這台電腦"
    return provider.name


def _ai_note(rule: str, title: str, path: str, message: str) -> Finding:
    return Finding(rule_id=rule, source="ai", category="maintainability", severity=Severity.LOW,
                   title=title, message=message, file_path=path, line_start=1, line_end=1, verified=False)


def _architecture_lines(module: str, graph, parsed_by_module: dict[str, ParsedFile], deep: bool,
                        cycles: list[list[str]] | None) -> list[str]:
    """給 AI 的架構資訊:匯入誰、被誰匯入(deep 時附上對方的函式)、被很多模組依賴、在循環依賴裡。"""
    lines = []
    for label, neighbours in (("匯入", sorted(graph.successors(module))), ("被匯入", sorted(graph.predecessors(module)))):
        for other in neighbours[:8]:
            text = f"- 架構:{label} {other}({parsed_by_module[other].path})"
            if deep:
                names = [s.qualname.rsplit(".", 1)[-1] for s in parsed_by_module[other].symbols if s.kind != "module"][:20]
                text += f":{', '.join(names) or '沒有函式或類別'}"
            lines.append(text)
    dependents = graph.in_degree(module)
    if dependents >= 4:
        lines.append(f"- 架構:有 {dependents} 個模組匯入這個檔案,改動對外行為的風險高。")
    lines += ["- 架構:這個模組在循環依賴裡:" + " ↔ ".join(cycle) for cycle in cycles or [] if module in cycle]
    return lines


def _context_for(module: str, graph, parsed_by_module: dict[str, ParsedFile], deep: bool = True,
                 cycles: list[list[str]] | None = None, flows: list | None = None,
                 usages: list[dict] | None = None) -> str:
    """給 AI 的架構與資料流資訊,讓它不是只看單一檔案。

    架構:這個模組匯入誰、被誰匯入(deep 模式再附上對方有哪些函式)、是否在循環依賴裡。
    資料流:這個檔案每個函式的輸入與輸出,哪些是未驗證的外部輸入、哪些是危險操作。
    資料庫:這個檔案讀寫哪些資料表。
    """
    lines = _architecture_lines(module, graph, parsed_by_module, deep, cycles) if module in graph else []
    path = parsed_by_module[module].path if module in parsed_by_module else ""
    for flow in [fl for fl in flows or [] if fl.path == path][:12]:
        inputs = "、".join(i["label"] + ("(未驗證的外部輸入)" if i.get("tainted") else "") for i in flow.inputs)
        outputs = "、".join(o["label"] + ("(危險操作,收到未驗證的輸入)" if o.get("tainted") else "")
                           for o in flow.outputs)
        lines.append(f"- 資料流:{flow.symbol.rsplit('.', 1)[-1]}() 輸入 {inputs or '沒有'};輸出 {outputs or '沒有'}"
                     + (";有做輸入驗證" if flow.validated else ""))
    tables: dict[str, set[str]] = {}
    for usage in usages or []:
        if usage["path"] == path:
            tables.setdefault(usage["table"], set()).add("讀" if usage["mode"] == "read" else "寫")
    for table, modes in sorted(tables.items())[:12]:
        lines.append(f"- 資料庫:{'、'.join(sorted(modes))}資料表 {table}")
    return "\n".join(lines)


def _streaks(history: list[tuple[int, datetime, set[str]]], fingerprints: set[str]) -> dict[str, int]:
    """每個指紋連續存在了幾次檢測(含這一次)。"""
    result = {}
    for fp in fingerprints:
        count = 1
        for _scan_id, _when, seen in history:
            if fp not in seen:
                break
            count += 1
        result[fp] = count
    return result


def _imports_by_path(graph, parsed) -> dict[str, set[str]]:
    """{檔案: 它匯入的檔案}。"""
    path_of = {p.module: p.path for p in parsed}
    result: dict[str, set[str]] = {}
    for importer, imported in graph.edges():
        if importer in path_of and imported in path_of:
            result.setdefault(path_of[importer], set()).add(path_of[imported])
    return result


def _line_hashes(text: str) -> list[str]:
    """每一行的短雜湊(去掉前後空白)。存下來,下次檢測用它算出改了哪些行;不存程式內容本身。"""
    # 這裡的雜湊只是用來比對哪幾行改過,不是用來保護任何東西;明講用途,不靠關掉檢查
    return [hashlib.md5(line.strip().encode("utf-8"), usedforsecurity=False).hexdigest()[:6] for line in text.splitlines()]


def _changed_lines(before: list[str], after: list[str], text: str) -> list[int]:
    """這個檔案現在的哪些行是改過或新加的(只算有程式的行,空行與註解不算)。"""
    lines = text.splitlines()
    changed: list[int] = []
    for tag, _i1, _i2, j1, j2 in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if tag in ("replace", "insert"):
            changed += range(j1 + 1, j2 + 1)
        elif tag == "delete" and j1 < len(after):
            changed.append(j1 + 1)                       # 刪掉了幾行:記在緊接著的那一行
    return [n for n in changed if n <= len(lines) and lines[n - 1].strip() and not lines[n - 1].lstrip().startswith("#")]


def _architecture_diff(current: dict, previous: dict | None) -> dict:
    if previous is None:
        return {}

    def parts(graph: dict) -> tuple[set[str], set[str]]:
        nodes = {n["data"]["id"] for n in graph.get("nodes", []) if not n["data"]["id"].startswith("pkg:")}
        edges = {f"{e['data']['source']} → {e['data']['target']}" for e in graph.get("edges", [])}
        return nodes, edges

    now_nodes, now_edges = parts(current)
    old_nodes, old_edges = parts(previous)
    return {"addedModules": sorted(now_nodes - old_nodes), "removedModules": sorted(old_nodes - now_nodes),
            "addedDependencies": sorted(now_edges - old_edges)[:50],
            "removedDependencies": sorted(old_edges - now_edges)[:50]}


# 只有看整個專案才有意義的檢查:按模組檢測時不跑,它們上一次的結果原樣沿用
PROJECT_WIDE_RULES = ("DEAD001", "PRD008", "HYG003", "HYG004", "CI001", "CI002", "CI003", "DEP0", "REQ", "LIC", "CFG-GHA-TAG",
                      "CFG-GHA-NOPERM", "SG-", "GL-", "DEP-", "NPM-", "OSV-", "MYPY-", "ES-", "CPPCHECK-", "GOSEC-",
                      "BRAKEMAN-")


def rules_signature(mode: str) -> str:
    """這一版的檢查規則與知識庫的指紋。和上一次不同時,「略過沒問題的檔案」不能用:舊的結論是用舊規則得到的。"""
    from codereview import __version__, knowledge
    from codereview.ai.reviewer import prompt_version
    from codereview.checks.catalog import CATALOG

    text = "|".join([__version__, mode, prompt_version(), knowledge.version(), ",".join(sorted(c.id for c in CATALOG))])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def plan_scope(root: Path, store: Store, mode: str, options: "ScanOptions", files: list, graph, by_path: dict) -> dict:
    """這次要檢查哪些檔案。

    回傳 {kind: full/modules, targets: 要檢查的路徑, limited: 是不是只檢查一部分, skipped: 略過的沒問題的檔案,
          notes: 要寫進紀錄的說明, signature: 規則的指紋}。
    略過「沒問題」的檔案要同時符合:和上一次一樣;上一次沒有待處理的問題;它直接匯入的檔案也沒改;
    規則與知識庫和上一次一樣(而且是同一種檢測方式)。
    """
    every = {f.path for f in files}
    signature = rules_signature(mode)
    notes: list[str] = []
    previous_id = store.latest_scan_id(root)
    kind = "modules" if options.scope_paths else "full"
    targets = (set(options.scope_paths) & every) if options.scope_paths else set(every)
    if kind == "modules" and previous_id is None:
        notes.append("這個專案還沒有完整檢測過,沒有可以沿用的結果,這次改成檢查整個專案。")
        kind, targets = "full", set(every)
    skipped: set[str] = set()
    if options.skip_clean:
        previous_info = store.scan_info(previous_id) if previous_id is not None else None
        if previous_info is None:
            notes.append("第一次檢測,沒有「上一次」可以比,這次不略過任何檔案。")
        elif previous_info["extra"].get("rulesSignature") != signature:
            notes.append("檢查規則、知識庫或檢測方式和上一次不同,上一次的結論不能直接沿用,這次不略過任何檔案。")
        else:
            skipped, kept_modules = _clean_files(root, store, previous_id, options, files, graph, by_path, targets)
            targets -= skipped
            notes.append(f"略過 {len(skipped)} 個已經沒問題、也沒有改過的檔案(它們匯入的檔案也沒改);它們上一次的結果原樣沿用。"
                         + (f"有改過的模組與它的相關模組共 {len(kept_modules)} 個,裡面的檔案都照常檢查。" if kept_modules else ""))
    limited = kind == "modules" or bool(skipped)
    if kind == "modules":
        notes.append(f"{options.scope_label or '按模組檢測'}:這次檢查 {len(targets)} 個檔案,其餘 {len(every) - len(targets) - len(skipped)} 個檔案沿用上一次的結果。"
                     "只有看整個專案才有意義的檢查(沒人用的程式、重複的程式碼、套件與授權、CI 設定、專案測試、"
                     "Semgrep 等全專案工具)這次不跑,沿用上一次。")
    return {"kind": kind, "targets": targets, "limited": limited, "skipped": skipped, "notes": notes, "signature": signature}


def _clean_files(root: Path, store: Store, previous_id: int, options: "ScanOptions", files: list, graph, by_path: dict,
                 targets: set[str]) -> tuple[set[str], set[str]]:
    """可以略過的檔案:沒改過、上一次沒有待處理的問題、直接匯入的檔案也沒改。回傳 (略過的, 照常檢查的模組)。"""
    previous_sha = {row["path"]: row["sha256"] for row in store.files_of(previous_id)}
    changed = {f.path for f in files if not f.sha256 or previous_sha.get(f.path) != f.sha256}
    marks = store.marks(root)
    open_files = {row["file_path"] for row in store.findings_of(previous_id)
                  if row["verified"] and not marks.get(row["fingerprint"], row.get("mark", ""))}
    imports = _file_imports(graph, by_path)
    skipped = {p for p in targets if p not in changed and p not in open_files and not (imports.get(p, set()) & changed)}
    kept_modules = _related_modules(imports, changed) if options.keep_related and changed else set()
    if kept_modules:
        from codereview import modules as module_map

        skipped = {p for p in skipped if module_map.module_of(p) not in kept_modules}
    return skipped, kept_modules


def _file_imports(graph, by_path: dict) -> dict[str, set[str]]:
    """每個檔案直接匯入的專案內檔案。"""
    module_path = {p.module: p.path for p in by_path.values()}
    imports: dict[str, set[str]] = {}
    for importer, imported in graph.edges():
        if importer in module_path and imported in module_path:
            imports.setdefault(module_path[importer], set()).add(module_path[imported])
    return imports


def _related_modules(imports: dict[str, set[str]], changed: set[str]) -> set[str]:
    """改過的模組,加上匯入它或被它匯入的模組。"""
    from codereview import modules as module_map

    touched_modules = {module_map.module_of(p) for p in changed}
    kept_modules = set(touched_modules)
    for importer, imported in ((a, b) for a, targets_of in imports.items() for b in targets_of):
        a, b = module_map.module_of(importer), module_map.module_of(imported)
        if a in touched_modules:
            kept_modules.add(b)
        if b in touched_modules:
            kept_modules.add(a)
    return kept_modules


def _project_wide(rule_id: str) -> bool:
    return rule_id.startswith(PROJECT_WIDE_RULES)


def run_scan(root: Path | str, store: Store, mode: str = "standard",
             provider: AIProvider | None = None, runner: Runner = run_tool,
             progress: Callable[[str], None] = lambda stage: None,
             options: ScanOptions | None = None,
             detail: Callable[[dict], None] | None = None) -> ScanResult:
    """執行一次檢測(說明見 _run_scan)。不管怎麼結束(完成、取消、記憶體不足、出錯),
    這次開的子行程池都會關掉,不會留著還在跑的子行程。"""
    mark = file_pool.opened()
    try:
        return _run_scan(root, store, mode, provider, runner, progress, options, detail)
    finally:
        file_pool.close_opened(mark)


class _Reporter:
    """檢測過程的細節交給畫面:正在處理什麼、說明、這個階段的結論、每個工具的結果。"""

    def __init__(self, detail: Callable[[dict], None] | None, tools: dict[str, str]):
        self.detail, self.tools = detail, tools

    def item(self, text: str, done: int, total: int, path: str = "") -> None:
        check_cancel()
        if self.detail:
            self.detail({"type": "item", "text": text, "done": done, "total": total, "path": path})

    def note(self, text: str, level: str = "info", path: str = "") -> None:
        check_cancel()
        if self.detail:
            self.detail({"type": "note", "text": text, "level": level, "path": path})

    def conclude(self, text: str, skipped: bool = False) -> None:
        if self.detail:
            self.detail({"type": "result", "text": text, "skipped": skipped})

    def tool_note(self, name: str, count: int) -> None:
        label = TOOL_LABELS.get(name, name)
        if self.tools[name] == "ran":
            self.note(f"{label}:找到 {count} 個問題。" if count else f"{label}:沒有發現問題。", "found" if count else "info")
        elif self.tools[name] == "failed":
            self.note(f"{label}:執行失敗,這次沒有結果。", "warn")
        else:
            self.note(f"{label}:沒有安裝或不適用,跳過。")


def _scope_notes(excludes: tuple[str, ...], skipped_files: list[dict], note) -> int:
    """檢測紀錄寫上範圍:專案設定排除的、.argus.toml 加回來的(「!路徑」)、略過的資料夾與檔案。
    回傳略過的「檔案」數(預設略過的資料夾不算)。"""
    excluded = [e for e in excludes if not e.startswith("!")]
    included = [e[1:] for e in excludes if e.startswith("!")]
    if excluded:
        note("依專案設定排除:" + "、".join(excluded))
    if included:
        note("依 .argus.toml 加回預設不檢測的資料夾:" + "、".join(included))
    for skipped in skipped_files[:50]:
        note(f"略過 {skipped['path']}:{skipped['reason']}", "warn")
    return sum(1 for s in skipped_files if not s.get("folder"))


def _discover_and_parse(root: Path, options: "ScanOptions", runner: Runner, progress, report: "_Reporter", detail):
    """探索檔案、讀內容、解析 Python 與其他語言的匯入關係。回傳下面會用到的每一樣東西。"""
    note, conclude = report.note, report.conclude
    progress("探索檔案")
    files, skipped_files = discover_report(root, options.excludes)
    skipped_count = _scope_notes(options.excludes, skipped_files, note)
    if detail:
        detail({"type": "files", "files": [{"path": f.path, "loc": f.loc, "language": f.language} for f in files]})
    before = snapshot(files)
    tool_hits: list[str] = []
    if runner is run_tool:
        # 專案內容和上次完全一樣時,檢查工具的輸出直接沿用(只包住預設的執行方式;測試傳進來的假工具不包)
        runner = cached(runner, root, tree_state(root, options.excludes), tool_hits)
    sources = {f.path: read_text(root, f.path) for f in files}
    python_files = [f for f in files if f.language == "python"]
    by_language = Counter(f.language for f in files)
    conclude(f"找到 {len(files)} 個程式檔,共 {sum(f.loc for f in files):,} 行("
             + "、".join(f"{LANGUAGE_LABELS.get(k, k)} {n}" for k, n in by_language.most_common()) + ")。"
             + (f"略過 {skipped_count} 個檔案(過大或是產生的檔案)。" if skipped_count else "")
             if files else "這個資料夾裡沒有支援的程式檔。")
    kinds = config_kinds(root, files, sources)
    code_files = [f for f in files if f.language in CODE_LANGUAGES]
    parsed, by_path, by_module, findings = _parse_all(files, python_files, sources, progress, report)
    return (files, skipped_files, sources, python_files, kinds, code_files, parsed, by_path, by_module, by_language,
            findings, runner, tool_hits, before)


def _parse_all(files: list, python_files: list, sources: dict[str, str], progress, report: "_Reporter"):
    """解析 Python(函式、類別、匯入)與其他語言(只有匯入)。回傳 (解析結果, 依路徑, 依模組, 語法錯誤的問題)。"""
    item, note, conclude = report.item, report.note, report.conclude
    progress("解析程式")
    parsed = []
    for index, f in enumerate(python_files, 1):
        item(f"解析 {f.path}", index, len(files), f.path)
        parsed.append(parse_python(f.path, sources[f.path]))
    others = [(f.path, f.language, sources[f.path]) for f in files if f.language in SUPPORTED]
    if others:
        item(f"解析 {len(others)} 個其他語言的檔案(只讀取匯入關係)", len(python_files) + len(others), len(files))
    parsed += parse_generic_files(others)
    by_path = {p.path: p for p in parsed}
    by_module = {p.module: p for p in parsed}
    findings: list[Finding] = [_parse_error(p) for p in parsed if p.error]
    for p in parsed:
        if p.error:
            note(f"{p.path} 無法解析:{p.error}", "warn")
    symbol_count = sum(1 for p in parsed for s in p.symbols if s.kind != "module")
    conclude(f"解析了 {len(parsed)} 個檔案,找到 {symbol_count} 個函式與類別"
             + (f";{len(findings)} 個檔案有語法錯誤。" if findings else "。"))
    return parsed, by_path, by_module, findings


def _architecture(parsed: list, findings: list[Finding], progress, report: "_Reporter", detail):
    """模組之間的依賴、循環依賴、樞紐模組。問題直接加進 findings。回傳 (圖, 循環)。"""
    note, conclude = report.note, report.conclude
    progress("建立架構圖")
    graph = build_module_graph(parsed)
    cycles = find_cycles(graph)
    if detail:
        in_cycle = {node: i for i, cycle in enumerate(cycles) for node in cycle}
        detail({"type": "graph", "links": [
            {"source": graph.nodes[a]["path"], "target": graph.nodes[b]["path"],
             "cycle": a in in_cycle and in_cycle.get(a) == in_cycle.get(b)} for a, b in graph.edges]})
    findings += cycle_findings(graph, cycles)
    for cycle in cycles:
        note("循環依賴:" + " ↔ ".join(cycle), "found")
    hubs = hygiene.hub_findings(graph)
    findings += hubs
    for hub in hubs:
        note(f"{hub.file_path}:{hub.title}", "found", hub.file_path)
    conclude(f"{graph.number_of_nodes()} 個模組,{graph.number_of_edges()} 條依賴,"
             + (f"{len(cycles)} 組循環依賴。" if cycles else "沒有循環依賴。"))

    return graph, cycles


def _apply_scope(root: Path, store: Store, mode: str, options: "ScanOptions", files_all: list, python_all: list,
                 code_all: list, kinds: dict, graph, parsed: list, by_path: dict, report: "_Reporter"):
    """這次要檢查哪些檔案(全專案、按模組、略過沒問題的檔案),以及資料流的摘要要算哪些檔案。"""
    note = report.note
    files, python_files, code_files = files_all, python_all, code_all
    scope = plan_scope(root, store, mode, options, files_all, graph, by_path)
    targets, limited, scoped = scope["targets"], scope["limited"], scope["kind"] == "modules"
    for line in scope["notes"]:
        note(line, "info")
    if limited:
        files = [f for f in files_all if f.path in targets]
        python_files = [f for f in python_all if f.path in targets]
        code_files = [f for f in code_all if f.path in targets]
        kinds = {p: k for p, k in kinds.items() if p in targets}
    # 資料流要追得到「經過範圍外的函式才流進危險操作」:摘要要算範圍內的檔案,加上它們直接或間接匯入的檔案
    module_of_path = {p.path: p.module for p in parsed}
    path_of_module_all = {p.module: p.path for p in parsed}
    summary_paths = set(targets)
    if limited:
        for path in list(targets):
            module = module_of_path.get(path)
            if module in graph:
                summary_paths |= {path_of_module_all[m] for m in nx.descendants(graph, module) if m in path_of_module_all}

    return scope, targets, limited, scoped, files, python_files, code_files, kinds, summary_paths


def _reusable_ai(previous_rows: list[dict], previous_extra: dict, unchanged: set[str], mode: str, ai_model: str) -> set[str]:
    """上次這個檔案有被 AI 完整審查過(同一種檢測方式、同一個模型)、這次內容沒改:AI 的結果可以沿用。"""
    previous_ai = previous_extra.get("context", {}).get("tools", {}).get("ai") == "ran" \
        and previous_extra.get("context", {}).get("mode") == mode \
        and previous_extra.get("aiModel", ai_model) == ai_model
    if not previous_ai:
        return set()
    incomplete = {row["file_path"] for row in previous_rows if row["rule_id"] in ("AI-CAP", "AI-FAIL")}
    return (unchanged & set(previous_extra.get("aiReviewed", unchanged))) - incomplete


def _risky_changes(root: Path, changes: dict | None, sources: dict[str, str]) -> tuple[dict, dict[str, list[dict]]]:
    """改過的檔案:拿上一次檢測時留下的內容來比,找出邏輯被改到的行(比較、條件、計算、例外)。
    回傳 (上一次的內容, {檔案: 改到邏輯的行}),並把摘要寫進 changes。"""
    before_text = snapshots.load(root) if changes and changes["changed"] else {}
    risky: dict[str, list[dict]] = {}
    for path in changes["changed"] if changes else []:
        if path in before_text and path in sources:
            items = change_checks.risky_changes(before_text[path], sources[path])
            if items:
                risky[path] = items
    if changes is not None:
        changes["risky"] = [{"path": path, **item} for path in sorted(risky) for item in risky[path]][:80]
        changes["riskyTotal"] = sum(len(v) for v in risky.values())
        changes["compared"] = sum(1 for path in changes["changed"] if path in before_text)
        # 改動的風險分級(第 3 代,參考 Trail of Bits 的 differential-review)
        changes["riskTiers"] = change_risk.triage(changes["changed"], changes["added"], before_text, sources, risky,
                                                  sorted(sources))
    return before_text, risky


def _changes_since(root: Path, store: Store, previous_id, previous_rows: list[dict], previous_extra: dict, files_all: list,
                   sources: dict[str, str], options: "ScanOptions", skipped_files: list, parsed: list, graph, mode: str,
                   ai_model: str):
    """和上一次檢測比:哪些檔案沒改(可以沿用 AI 的結果)、改了、多了、不見了,範圍外的檔案有沒有改,
    改過的行裡哪些是邏輯,以及因為匯入的檔案改了而要重新請 AI 看的檔案。"""
    # 內容雜湊和上次檢測相同的檔案
    previous_sha = {f["path"]: f["sha256"] for f in store.files_of(previous_id)} if previous_id is not None else {}
    unchanged = {f.path for f in files_all if f.sha256 and previous_sha.get(f.path) == f.sha256}
    reusable = _reusable_ai(previous_rows, previous_extra, unchanged, mode, ai_model)
    # 和上次比,哪些檔案改了、多了、不見了
    current_paths = {f.path for f in files_all}
    changes = None
    if previous_id is not None:
        changes = {"changed": sorted(p for p in current_paths if p in previous_sha and p not in unchanged),
                   "added": sorted(current_paths - set(previous_sha)),
                   "removed": sorted(set(previous_sha) - current_paths)}
    # 不在檢測範圍的檔案(被設定排除、太大、產生的檔案)有沒有改:看不到裡面,但改了要講
    outside = outside_scope(root, options.excludes, skipped_files)
    before_outside = previous_extra.get("outsideScope")
    if changes is not None:
        changes["unscanned"] = sorted(p for p, sha in outside.items() if before_outside.get(p) != sha) \
            if before_outside is not None else []
    # 檔案自己沒改,但它匯入的檔案改了:它的行為可能跟著變,AI 要重新看(例如被呼叫的函式被改名或刪掉)
    module_path = {p.module: p.path for p in parsed}
    touched = set(changes["changed"]) | set(changes["added"]) if changes else set()
    before_text, risky = _risky_changes(root, changes, sources)
    recheck = {module_path[importer] for importer, imported in graph.edges()
               if module_path.get(imported) in touched and importer in module_path} - touched
    recheck &= reusable
    reusable -= recheck
    return unchanged, reusable, changes, touched, module_path, before_text, risky, outside, recheck


def _stress(root: Path, options: "ScanOptions", python_files: list, python_all: list, previous_extra: dict, targets,
            limited: bool, touched: set[str], findings: list[Finding], tools: dict[str, str], report: "_Reporter"):
    """壓力測試:資料量放大時會不會變慢得很快、逾時或當掉(和行為基準一樣在副本上執行;實測以上才做)。
    問題加進 findings;回傳這次的狀態(存起來,下次沿用沒改過的檔案的結論)。"""
    item, note = report.item, report.note
    stress_state = previous_extra.get("stress")
    if options.behaviour and options.stress and python_files:
        item("壓力測試:把資料放大,看函式會不會變慢得很快或當掉", 1, 1)
        rerun = (set(targets) if limited else None) if not stress_state else (
            (touched & targets) if limited else touched)
        produced, stress_state = stress_check.check(
            root, [{"path": f.path, "language": f.language} for f in python_all],
            stress_state, rerun, budget=options.stress_budget or stress_check.TIME_BUDGET, low_memory=memory.low,
            only=set(targets) if limited else None)
        findings += produced
        tools["stress"] = "ran"
        for found in produced:
            note(f"{found.file_path}:{found.line_start} {found.title}", "found", found.file_path)
        note(f"壓力測試:這次測了 {stress_state['tested']} 個函式(資料放大到 "
             + "、".join(f"{n:,}" for n in stress_check.SIZES) + " 筆),"
             + f"{stress_state['flagged']} 個資料一多就有問題"
             + (f";{stress_state['pending']} 個超過時間上限、留到下一次" if stress_state["pending"] else "")
             + ";沒改過的檔案沿用上一次的結論。", "found" if produced else "info")
    else:
        tools["stress"] = "skipped"
    return stress_state


def _changed_line_coverage(changes: dict | None, touched: set[str], python_all: list, sources: dict[str, str],
                           previous_extra: dict, ran: bool, behaviour_state: dict | None):
    """這次改了哪些行,其中哪些被行為比對真的執行到(寫進 changes["lines"])。回傳 (每行的雜湊, 改過的行, 沒被執行到的行)。"""
    line_hashes = {f.path: _line_hashes(sources[f.path]) for f in python_all}
    before_hashes = previous_extra.get("lineHashes")
    touched_lines: dict[str, list[int]] = {}
    blind: dict[str, list[int]] = {}
    if changes is not None:
        if before_hashes is not None:
            for path in sorted(touched):
                if path in line_hashes:
                    numbers = _changed_lines(before_hashes.get(path, []), line_hashes[path], sources[path])
                    if numbers:
                        touched_lines[path] = numbers
        seen_lines = {path: set(numbers) for path, numbers in (behaviour_state or {}).get("covered", {}).items()} if ran else {}
        blind = {path: [n for n in numbers if n not in seen_lines.get(path, ())] for path, numbers in touched_lines.items()}
        total = sum(len(v) for v in touched_lines.values())
        unseen = sum(len(v) for v in blind.values())
        changes["lines"] = {
            "known": before_hashes is not None, "dynamic": ran, "changed": total, "exercised": total - unseen,
            "blind": [{"path": path, "lines": behaviour_check.ranges(numbers), "count": len(numbers)}
                      for path, numbers in sorted(blind.items()) if numbers][:30]}
    return line_hashes, touched_lines, blind


def _ai_designed_inputs(root: Path, store: Store, mode: str, provider, options: "ScanOptions", sources: dict[str, str],
                        file_rows: list[dict], ai_cases: dict, touched: set[str], usage: Usage, report: "_Reporter") -> int:
    """深度檢測:請 AI 讀函式,設計能走到更多分支的模擬資料(寫進 ai_cases)。每個函式只問一次(參數變了才重問),
    之後一直沿用。回傳這次問了幾個函式。"""
    item, note = report.item, report.note
    asked = 0
    # 深度檢測:請 AI 讀函式,設計能走到更多分支的模擬資料。每個函式只問一次(參數變了才重問),之後一直沿用
    item("請 AI 替函式設計模擬資料,讓行為比對走到更多分支", 1, 1)
    for function in behaviour_check.wanted_inputs(root, file_rows, ai_cases, touched, options.ai_inputs):
        if _ai_blocked(function["path"], options):
            continue
        if _over_cap(options, usage):
            break
        body = "\n".join(sources[function["path"]].splitlines()[function["line"] - 1:function["endLine"]])
        example = behaviour_check._cases(function, None)[0]["input"]
        names = [p["name"] for p in function["params"]]
        try:
            suggested, input_usage = extras.suggest_inputs(provider, store.ai_cache, function["signature"], body,
                                                            names, example)
        except Exception as exc:  # noqa: BLE001 - 這一步失敗不能讓檢測中斷
            note(f"{function['path']}:AI 沒有產生模擬資料({type(exc).__name__})", "warn")
            continue
        usage.add(input_usage)
        asked += 1
        ai_cases[function["symbol"]] = {"params": names, "cases": suggested}
    note(f"AI 這次替 {asked} 個函式設計了模擬資料;目前共有 {sum(1 for v in ai_cases.values() if v['cases'])} 個函式有 AI 設計的資料。")
    return asked


def _self_check(report: "_Reporter") -> dict:
    """先確認檢查引擎真的在運作:工具壞掉時最怕的是「看起來像問題變少了」。回傳自我檢查的結果。"""
    note = report.note
    self_check = selfcheck.run()
    for probe in self_check["items"]:
        if not probe["ok"]:
            note(f"自我檢查沒有通過:{probe['name']}({probe['detail']})。這次的結果可能不完整。", "warn")
    note(f"自我檢查:{self_check['total']} 個內建樣本,{self_check['passed']} 個符合預期。"
         if self_check["ok"] else
         f"自我檢查:{self_check['total']} 個內建樣本只有 {self_check['passed']} 個符合預期,品質門檻不會顯示通過。",
         "info" if self_check["ok"] else "warn")
    return self_check


def _start_tools(root: Path, runner: Runner, python_files: list, optional: list, skip_tools: set[str], scoped: bool,
                 report: "_Reporter") -> "Ahead":
    """外部的檢查工具同時啟動:它們各自是另一個程式、只讀專案的檔案、彼此無關。這裡先全部開始跑,
    之後仍然照原本的順序一個一個拿結果、寫紀錄,所以問題清單的內容與順序和一個一個跑完全一樣,只是不用排隊等。"""
    note = report.note
    ahead = Ahead(tool_workers())
    for name, run in (("ruff", run_ruff), ("bandit", run_bandit)):
        if python_files and importlib.util.find_spec(name) is not None:
            ahead.start(name, lambda run=run: run(root, runner))
    for name, run in optional:
        if name not in skip_tools and not scoped:
            ahead.start(name, lambda run=run: run(root, runner))
    if ahead.workers > 1:
        note(f"外部的檢查工具同時執行(最多 {ahead.workers} 個一起跑);結果照固定的順序合併,和一個一個跑相同。")
    return ahead


def _plan_file_checks(python_files: list, files: list, kinds: dict, by_path: dict) -> dict[str, list]:
    """逐檔的檢查(純 Python):每個檔案要做哪些檢查。大型專案時先分給幾個子行程算,之後照原本的順序拿結果。"""
    T = file_pool.TEXT
    calls_of: dict[str, list] = {}

    def plan(path: str, run, *args) -> None:
        calls_of.setdefault(path, []).append((file_pool.target(run), args))

    for f in python_files:
        module_name = by_path[f.path].module if f.path in by_path else f.path
        plan(f.path, complexity_findings, f.path, T)
        plan(f.path, max_complexity, T)
        plan(f.path, logic_checks.logic_findings, f.path, T, module_name)
        plan(f.path, scale_checks.python_findings, f.path, T, module_name)
        plan(f.path, prod_checks.python_findings, f.path, T, module_name)
        plan(f.path, deep_checks.python_findings, f.path, T, module_name)
        plan(f.path, more_checks.python_findings, f.path, T, module_name)
    for f in files:
        plan(f.path, secret_findings, f.path, T)
        plan(f.path, injection_findings, f.path, T)
        if f.language in ("javascript", "typescript"):
            plan(f.path, extra_checks.javascript_findings, f.path, T)
        if f.language in CODE_LANGUAGES:
            plan(f.path, patterns.pattern_findings, f.path, T, f.language)
            plan(f.path, insecure_defaults.findings, f.path, T)
        elif f.language in ("yaml", "dockerfile"):
            plan(f.path, insecure_defaults.findings, f.path, T)
        elif f.language in patterns.SCRIPT:
            plan(f.path, patterns.pattern_findings, f.path, T, f.language)
        elif f.language == "notebook":
            plan(f.path, notebook_checks.findings, f.path, T)
        elif f.language in template_checks.TEMPLATE_LANGUAGES:
            plan(f.path, template_checks.findings, f.path, T, f.language)
        if f.language in INFRA_LANGUAGES:                       # 第 22 代:部署設定:Helm、Ansible、Nginx、CloudFormation、Kubernetes
            plan(f.path, infra_checks.findings, f.path, T)
        if app_config_checks.kind_of(f.path):                   # 第 20 代:手機 App 與 Spring 的設定
            plan(f.path, app_config_checks.findings, f.path, T)
        if f.language in taint_lite.LANGUAGES:                  # 第 19 代:Python 以外的資料流
            plan(f.path, taint_lite.findings, f.path, T, f.language)
        if f.language == "qml":
            plan(f.path, scale_checks.qml_findings, f.path, T)
    for path, kind in kinds.items():
        plan(path, config_checks.config_findings, path, T, kind)
    return calls_of


def _script_and_notebook_checks(guarded, files: list, sources: dict[str, str]) -> list[Finding]:
    """第 18 代:Shell、PowerShell 腳本的危險寫法、notebook 的程式格、Vue/Svelte/HTML 樣板。"""
    found = _each_file(guarded, "危險寫法", _script_files(files), patterns.pattern_findings, sources,
                       more=lambda f: (f.language,))
    notebooks = [f for f in files if f.language == "notebook"]
    templates = [f for f in files if f.language in template_checks.TEMPLATE_LANGUAGES]
    found += _each_file(guarded, "notebook", notebooks, notebook_checks.findings, sources)
    infra = [f for f in files if f.language in INFRA_LANGUAGES]   # 第 22 代:部署設定
    found += _each_file(guarded, "部署設定", infra, infra_checks.findings, sources)
    settings = [f for f in files if app_config_checks.kind_of(f.path)]   # 第 20 代:手機 App 與 Spring 的設定
    found += _each_file(guarded, "App 與 Spring 的設定", settings, app_config_checks.findings, sources)
    flows = [f for f in files if f.language in taint_lite.LANGUAGES]     # 第 19 代:Python 以外的資料流
    found += _each_file(guarded, "資料流", flows, taint_lite.findings, sources, more=lambda f: (f.language,))
    from codereview.dataflow import taint_cross            # 第 26 代起:跨檔案(JS/TS、Go、Java、Kotlin、C#、PHP)

    crossing = [(f.path, sources[f.path], f.language) for f in flows if f.language in taint_cross.LANGUAGES and f.path in sources]
    found += guarded("跨檔案資料流", "", [], taint_cross.findings, crossing) if len(crossing) > 1 else []
    return found + _each_file(guarded, "畫面樣板", templates, template_checks.findings, sources, more=lambda f: (f.language,))


INFRA_LANGUAGES = ("yaml", "nginx", "terraform", "apache", "dockerfile", "bicep")


def _dependency_checks(root: Path, guarded, scoped: bool) -> tuple[list[Finding], str]:
    """套件:requirements.txt 沒有鎖定版本,以及各語言的宣告檔與鎖定檔(第 23 代)。按模組檢測時不做(要看整個專案)。"""
    if scoped:
        return [], "skipped"
    found = extra_checks.unpinned_requirements(root) + guarded("套件宣告與鎖定檔", "", [], package_checks.findings, root)
    from codereview import project_file

    found += guarded(".argus.toml", "", [], project_file.audit_findings, root)     # 第 24 代:關掉或調低了資安規則
    from codereview.analyzers import credential_files

    found += guarded("放在專案裡的憑證檔", "", [], credential_files.findings, root)  # 第 26 代:私鑰、.npmrc、.pypirc…
    has_any = (root / "requirements.txt").is_file() or (root / "requirements-dev.txt").is_file() or package_checks.manifests(root)
    return found, "ran" if has_any else "skipped"


def _script_files(files: list) -> list:
    """Shell 與 PowerShell 腳本(第 18 代):只套用腳本自己的危險寫法規則,不畫進架構圖、不送 AI。"""
    return [f for f in files if f.language in patterns.SCRIPT]


def _config_files(files: list) -> list:
    """設定檔(YAML、Dockerfile):檢查 ${VAR:-預設} 的不安全預設值。"""
    return [f for f in files if f.language in ("yaml", "dockerfile")]


def _hygiene_per_file(files: list, sources: dict[str, str]) -> list[Finding]:
    """逐檔的程式碼衛生:衝突標記、累積的 TODO、SQL 檔裡危險的敘述。"""
    findings: list[Finding] = []
    for f in files:
        check_cancel()
        findings += hygiene.conflict_markers(f.path, sources[f.path])
        if f.language in CODE_LANGUAGES:
            findings += hygiene.todo_findings(f.path, sources[f.path])
        elif f.language == "sql":
            findings += hygiene.sql_file_findings(f.path, sources[f.path])
    return findings


def _other_text(root: Path, sources: dict[str, str]) -> str:
    """不是 Python 的檔案內容,加上幾個常見的設定檔:判斷「沒人用的程式」時,名稱可能只出現在這裡。"""
    text = "\n".join(content for path, content in sources.items() if not path.endswith(".py"))
    for name in ("pyproject.toml", "setup.cfg", "setup.py", "Procfile", "Makefile"):
        try:
            text += "\n" + (root / name).read_text(encoding="utf-8", errors="replace")[:200_000]
        except OSError:
            pass
    return text


def _project_wide_deep(root: Path, sources: dict[str, str], python_all: list) -> tuple[list[Finding], str]:
    """只有看整個專案才有意義的結構檢查:沒人用的程式、套件宣告、CI 的工作流程。回傳 (問題, 套件檢查的狀態)。"""
    python_sources = {f.path: sources[f.path] for f in python_all}
    findings = deep_checks.dead_code_findings(python_sources, _other_text(root, sources))
    supply_findings, state = deep_checks.dependency_findings(root, python_sources)
    findings += supply_findings
    findings += deep_checks.workflow_findings(root)
    return findings, state


class _Guard:
    """單一檔案的一項檢查:出錯時記下來、這個檔案略過這項檢查,檢測繼續。記憶體不足與取消照樣往外丟。
    已經在子行程裡算好的(precomputed),直接拿結果(和在這裡算的一模一樣)。資料流那一段會換一份 precomputed。"""

    def __init__(self, analysis_errors: list[dict], precomputed, report: "_Reporter"):
        self.analysis_errors, self.precomputed, self.report = analysis_errors, precomputed, report

    def run(self, check: str, path: str, default, run, *args, **kwargs):
        try:
            hit = self.precomputed.take(run, path)
            if hit is not None:
                return hit[1]
            return run(*args, **kwargs)
        except (MemoryError, memory.MemoryLow):
            raise
        except Exception as exc:  # noqa: BLE001 - 一個檔案出錯不能讓整個檢測中斷
            import traceback

            kind = exc.type_name if isinstance(exc, file_pool.RemoteCheckError) else type(exc).__name__
            trace = exc.trace if isinstance(exc, file_pool.RemoteCheckError) else \
                "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-4000:]
            self.analysis_errors.append({"check": check, "path": path, "error": f"{kind}: {exc}"[:500], "traceback": trace})
            self.report.note(f"{path} 的「{check}」檢查出錯,這個檔案略過這項檢查(上一次的結果沿用):{kind}: {exc}",
                             "warn", path)
            return default


def _each_file(guarded, check: str, files: list, run, sources: dict[str, str], more=lambda f: (), also=None) -> list[Finding]:
    """對每個檔案做一項逐檔檢查(run(路徑, 內容, *more(檔案)));also=(名稱, 檢查) 時同一個檔案接著做另一項。
    參數原本叫 extra:Bandit 把 extra(…) 當成 Django 的 QuerySet.extra 報 B610(第 15 代改名)。"""
    findings: list[Finding] = []
    for f in files:
        check_cancel()
        findings += guarded(check, f.path, [], run, f.path, sources[f.path], *more(f))
        if also is not None:
            findings += guarded(also[0], f.path, [], also[1], f.path, sources[f.path])
    return findings


def _complexity_checks(guarded, python_files: list, sources: dict[str, str]) -> tuple[list[Finding], dict[str, int]]:
    """函式複雜度的問題,與每個檔案最複雜的函式有多複雜。"""
    findings: list[Finding] = []
    complexity: dict[str, int] = {}
    for f in python_files:
        check_cancel()
        findings += guarded("複雜度", f.path, [], complexity_findings, f.path, sources[f.path])
        complexity[f.path] = guarded("複雜度", f.path, 0, max_complexity, sources[f.path])
    return findings, complexity


def _behaviour_rerun(state: dict | None, targets, limited: bool, changed: set[str]):
    """哪些檔案的函式要重新執行:第一次(沒有基準)時全部(按模組檢測時只限範圍內);之後只有改過的與匯入它們的。
    回傳 None 表示全部。"""
    if not state:
        return set(targets) if limited else None
    return changed & targets if limited else changed


def _behaviour_summary(state: dict) -> str:
    return (f"行為基準:{state['functions']} 個函式、{state['cases']} 組模擬資料;"
            f"這次重新執行 {state['ran']} 組,{state['changed']} 組和基準不同"
            + (f",{state['unstable']} 組每次結果都不一樣所以不比" if state["unstable"] else "")
            + (f",{state['pending']} 組超過時間上限、留到下一次" if state["pending"] else "") + "。")


def _behaviour(root: Path, store: Store, mode: str, provider, options: "ScanOptions", sources: dict[str, str],
               files_all: list, python_files: list, flows: list, previous_extra: dict, targets, limited: bool,
               touched: set[str], module_path: dict[str, str], graph, mark_details: dict, usage: Usage,
               findings: list[Finding], tools: dict[str, str], progress, report: "_Reporter") -> dict | None:
    """行為基準:改過的檔案(和匯入它們的檔案)裡的函式,用同樣的模擬資料再執行一次,和基準比。
    問題加進 findings;回傳這次的狀態(沒有做的話是上一次的)。"""
    item, note = report.item, report.note
    behaviour_state = previous_extra.get("behaviour")
    if options.behaviour and python_files:
        progress("資料流與資料庫分析")
        item("比對行為基準:同樣的輸入,結果有沒有變", 1, 1)
        dependents = {module_path[importer] for importer, imported in graph.edges()
                      if module_path.get(imported) in touched and importer in module_path}
        file_rows = [{"path": f.path, "language": f.language} for f in files_all]
        ai_cases = dict((behaviour_state or {}).get("aiCases", {}))
        asked = _ai_designed_inputs(root, store, mode, provider, options, sources, file_rows, ai_cases, touched, usage,
                                    report) if mode == "full" and provider is not None and options.ai_inputs > 0 else 0
        produced, behaviour_state = behaviour_check.check(
            root, file_rows, [flow.to_dict() for flow in flows],
            behaviour_state, _behaviour_rerun(behaviour_state, targets, limited, touched | dependents),
            {fp for fp, detail in mark_details.items() if detail.get("mark")},
            budget=options.behaviour_budget or behaviour_check.TIME_BUDGET, extra_cases=ai_cases)
        behaviour_state["aiAsked"] = asked
        findings += produced
        tools["behaviour"] = "ran"
        for found in produced:
            note(f"{found.file_path}:{found.line_start} {found.title}", "found", found.file_path)
        note(_behaviour_summary(behaviour_state), "found" if produced else "info")
    else:
        tools["behaviour"] = "skipped"
    return behaviour_state


def _reach(files_all: list, python_all: list, sources: dict[str, str], behaviour_state: dict | None, ran: bool, mode: str,
           report: "_Reporter"):
    """行為比對實際執行到哪些函式。沒有被執行到的,邏輯錯了不會被行為比對發現,要告訴人、也告訴 AI。
    回傳 (每個檔案的函式, 執行到的統計)。"""
    note = report.note
    found_symbols = file_symbols.extract_all(files_all, sources)
    reach = reach_check.measure(found_symbols, (behaviour_state or {}).get("covered"), ran,
                                {f.path for f in python_all})
    if reach["measured"] and reach["functions"]:
        note(f"實際執行:{reach['functions']} 個函式裡有 {reach['ran']} 個被模擬資料執行到;"
             f"{reach['neverTotal']} 個從來沒有被執行過,只經過規則" + ("與 AI" if mode in AI_MODES else "") + "的檢查。",
             "info" if reach["neverTotal"] * 4 <= reach["functions"] else "warn")
    return found_symbols, reach


def _taint_pass(guard: "_Guard", python_files: list, python_all: list, sources: dict[str, str], by_path: dict,
                summary_paths: set[str], file_workers: int, report: "_Reporter"):
    """資料流追蹤:先算整個專案的函式摘要(外部輸入經過別的檔案的函式才到危險操作時也追得到),再逐檔追蹤。
    大型專案時每個檔案的追蹤先分給子行程算(整個專案的函式摘要每個子行程只送一次),之後照原本的順序拿結果。
    回傳 (每個函式的資料流, 問題)。"""
    item, note = report.item, report.note
    flows: list[taint.FunctionFlow] = []
    findings: list[Finding] = []
    shared = taint.project_summaries({f.path: (sources[f.path], by_path[f.path].module) for f in python_all
                                      if f.path in summary_paths})
    if file_workers > 1 and python_files:
        guard.precomputed = file_pool.Precomputed()
        guard.precomputed.start([(f.path, sources[f.path], [(file_pool.target(taint.analyze_python),
                                                             (f.path, file_pool.TEXT, by_path[f.path].module, file_pool.CONTEXT))])
                                 for f in python_files], file_workers, context=shared)
    for index, f in enumerate(python_files, 1):
        check_cancel()
        item(f"追蹤資料流與 SQL:{f.path}", index, len(python_files), f.path)
        file_flows, taint_findings = guard.run("資料流", f.path, ([], []), taint.analyze_python,
                                               f.path, sources[f.path], by_path[f.path].module, external=shared)
        for found in taint_findings:
            note(f"{f.path}:{found.line_start} {found.title}", "found", f.path)
        flows += file_flows
        findings += taint_findings
    guard.precomputed.close()
    return flows, findings


def _database_pass(guarded, python_all: list, sources: dict[str, str], by_path: dict):
    """從每個 Python 檔讀出資料表(ORM 模型)、讀寫資料表的地方,與資料庫相關的問題。回傳 (資料表, 讀寫的地方, 問題)。"""
    tables: list = []
    usages: list[dict] = []
    findings: list[Finding] = []
    for f in python_all:
        check_cancel()
        orm_tables, file_usages, db_findings = guarded("資料庫", f.path, ([], [], []), dbschema.analyze_python,
                                                        f.path, sources[f.path], by_path[f.path].module)
        tables += orm_tables
        usages += file_usages
        findings += db_findings
    return tables, usages, findings


def _drop_numeric_sql(findings: list[Finding], python_files: list, sources: dict[str, str], report: "_Reporter") -> None:
    """別的工具在「值都先轉成數字才組進 SQL」的那幾行報的 SQL 注入是誤報:從 findings 拿掉並說明。"""
    # 第 30 代:只看有 B608 的檔案。原本每一個 Python 檔都重新解析一次(大專案 1,343 個檔案、十幾秒),
    # 結果只用在有 B608 的那幾個
    flagged = {f.file_path for f in findings if f.rule_id == "B608"}
    numeric_lines = {f.path: taint.numeric_sql_lines(sources[f.path]) for f in python_files
                     if f.path in flagged and f.path in sources}
    dropped = [f for f in findings if f.rule_id == "B608" and f.line_start in numeric_lines.get(f.file_path, ())]
    if dropped:
        gone = {id(f) for f in dropped}
        findings[:] = [f for f in findings if id(f) not in gone]
        report.note(f"{len(dropped)} 個 SQL 注入的回報被排除:組進查詢的值都先轉成了數字。")


def _apply_noise_filter(findings: list[Finding], options: "ScanOptions", report: "_Reporter") -> dict:
    """常見誤報類別預篩成「僅供參考」(只篩推測出來的問題;有證據的不篩)。回傳每一類篩了幾個,記在紀錄裡給可信度頁看。"""
    counts = noise.apply(findings, options.noise_filter, set(options.noise_disabled))
    total = sum(c["count"] for c in counts.values())
    if total:
        report.note(f"常見誤報類別預篩:{total} 個推測出來的問題改列為僅供參考("
                    + "、".join(f"{c['label']} {c['count']} 個" for c in counts.values()) + ")。")
    return counts


def _apply_suppressions(findings: list[Finding], sources: dict[str, str], options: "ScanOptions", mark_details: dict,
                        report: "_Reporter"):
    """程式裡用註解略過的、這個專案停用的規則:拿掉,但每一個都記下來(不會悄悄消失);其餘的套上現在的標記。
    回傳 (留下的問題, 略過的, 停用的規則與各略過幾個)。"""
    note = report.note
    findings, suppressed = suppress.apply(findings, sources)
    if suppressed:
        note(f"程式裡的註解略過了 {len(suppressed)} 個問題(每一個的理由都記在可信度頁)。")
    disabled = [dict(d) for d in options.disabled_rules]
    findings, skipped_by_rule = feedback.apply_disabled(findings, disabled)
    for d in disabled:
        d["skipped"] = skipped_by_rule.get(d["rule"], 0)
    if skipped_by_rule:
        note("依專案設定停用的規則略過了 " + "、".join(f"{rule} {n} 個" for rule, n in sorted(skipped_by_rule.items())) + "。")
    for problem in options.config_notes:
        note(problem)
    _override_severity(findings, dict(options.severity_overrides), note)
    # 同一行 Bandit 和自己的規則報了同一件事(表裡列出的組合):合成一個,兩個規則代號都留著(第 38 代 R4-1)。
    # 在略過與停用之後才合併:用註解略過、或停用其中一條規則時,另一條照舊單獨出現
    findings, merged = merge_same_line(findings)
    if merged:
        note(f"同一行由兩個工具回報的同一個問題合成一個:{merged} 個重複的回報併進另一個規則"
             "(兩個規則代號都列在問題上)。")
    for f in findings:
        check_cancel()
        f.mark = mark_of(f, mark_details)
    return findings, suppressed, disabled


def _share_merged_marks(store: Store, root: Path, findings: list[Finding], mark_details: dict) -> None:
    """合併的問題(同一行兩個工具):標記在任何一個規則的指紋上都算數。只補沒有標記的那幾個指紋,
    不改已經有的標記:以前標在 B105 上的誤報,合併後的 SEC001 也是誤報;合併後標的,哪天只剩其中一個工具回報也還在。
    畫面、匯出讀標記表時只看指紋,所以要寫進標記表,不能只在這次檢測裡算。"""
    for f in findings:
        others = fingerprints_of(f.also_reported)
        if not others or not f.mark:
            continue
        group = [f.fingerprint, *others]
        source = next((mark_details[fp] for fp in group if mark_details.get(fp, {}).get("mark")), None)
        if source is None:
            continue
        for fp in group:
            if not mark_details.get(fp, {}).get("mark"):
                store.set_mark(root, fp, source["mark"], source.get("reason", ""))
                mark_details[fp] = dict(source)


def _override_severity(findings: list[Finding], overrides: dict[str, str], note) -> None:
    """.argus.toml 的 [rules.severity](第 24 代):把這些規則的嚴重度改成專案要的;改了幾個寫進檢測紀錄。"""
    if not overrides:
        return
    from codereview import project_file

    changed: dict[str, int] = {}
    for f in findings:
        level = project_file.rule_level(f.rule_id, overrides)
        if level and level != f.severity.value:
            f.severity = Severity(level)
            changed[f.rule_id] = changed.get(f.rule_id, 0) + 1
    if changed:
        note("依 .argus.toml 調整了嚴重度:" + "、".join(f"{rule} {n} 個" for rule, n in sorted(changed.items())) + "。")


def _first_seen(diff, findings: list[Finding], previous_extra: dict, store: Store, root: Path, previous_id) -> dict[str, int]:
    """每個問題是第幾次檢測出現的(存檢測編號;0 代表這一次)。「新增」只會顯示一次檢測,
    下一次就變成「還沒處理」;有了這個,過幾次還是查得到它是什麼時候出現的。"""
    if diff is None:
        return {f.fingerprint: 0 for f in findings}
    earlier = previous_extra.get("firstSeen", {})
    known = {scan_id: seen for scan_id, _when, seen in store.fingerprint_history(root)}
    first_seen: dict[str, int] = {}
    for f in findings:
        prior_fp = diff.lineage.get(f.fingerprint)
        if prior_fp is None:
            first_seen[f.fingerprint] = 0
            continue
        value = earlier.get(prior_fp)
        if value is None:                           # 加入這個機制之前的檢測:往回找最早有它的那一次
            value = min((scan_id for scan_id, seen in known.items() if prior_fp in seen), default=previous_id)
        first_seen[f.fingerprint] = value or previous_id
    return first_seen


def _warn_gate(gate: dict, text: str) -> None:
    """門檻加一條提醒;原本是「通過」的降成「警告」。"""
    gate["reasons"].append({"level": "warn", "text": text})
    if gate["result"] == "pass":
        gate["reasons"] = [r for r in gate["reasons"] if r["level"] != "pass"]
        gate["result"], gate["label"] = "warn", "警告"


def _gate_warnings(gate: dict, analysis_errors: list[dict], limited: bool, touched: set[str], targets, scoped: bool,
                   files_all: list, changes: dict | None, breakdown: dict, report: "_Reporter") -> None:
    """門檻要補上的提醒:有檢查出錯的檔案、只檢查了一部分、改過的檔案不在範圍、範圍外的檔案改了、有問題沒計入分數。"""
    note = report.note
    if analysis_errors:
        broken = sorted({e["path"] for e in analysis_errors})
        _warn_gate(gate, f"有 {len(analysis_errors)} 項檢查在 {len(broken)} 個檔案上出錯,"
                         "那些檔案的這幾項檢查這次沒有做完,沿用上一次的結果;細節在檢測過程與「每一次執行」裡。")
    if limited:
        outside_changed = sorted(p for p in touched if p not in targets)
        gate["reasons"].append({"level": "info", "text": f"這次只檢查了 {len(targets)} 個檔案"
                                + ("(按模組)" if scoped else "") + f",其餘 {len(files_all) - len(targets)} 個檔案沿用上一次的結果。"})
        if outside_changed:
            _warn_gate(gate, f"有 {len(outside_changed)} 個改過的檔案不在這次的範圍:"
                             + "、".join(outside_changed[:5]) + ("…" if len(outside_changed) > 5 else "")
                             + "。它們的問題是上一次的,裡面改了什麼這次沒有檢查。")
            note(f"{len(outside_changed)} 個改過的檔案不在這次的範圍,沒有檢查。", "warn")
    unscanned = (changes or {}).get("unscanned", [])
    if unscanned:
        _warn_gate(gate, f"有 {len(unscanned)} 個不在檢測範圍的檔案和上次不一樣(被設定排除、太大,"
                         "或是產生的檔案):" + "、".join(unscanned[:5]) + ("…" if len(unscanned) > 5 else "")
                         + "。裡面改了什麼,這次沒有檢查。")
        note(f"{len(unscanned)} 個不在檢測範圍的檔案和上次不一樣,沒有檢查它們的內容。", "warn")
    if breakdown["excludedReview"]:
        gate["policyText"] += f"另有 {breakdown['excludedReview']} 個「需要人看」的問題沒有計入分數與門檻。"
        note(f"依專案設定,{breakdown['excludedReview']} 個「需要人看」的問題沒有計入分數與門檻。")


def _stale(current: list[Finding], streaks: dict[str, int]) -> list[dict]:
    """嚴重或高、連續好幾次檢測都還在的問題(拖最久的排前面)。"""
    stale = [{"fingerprint": f.fingerprint, "title": f.title, "severity": f.severity.value,
              "location": f"{f.file_path}:{f.line_start}", "streak": streaks[f.fingerprint]}
             for f in current
             if f.severity in (Severity.CRITICAL, Severity.HIGH) and streaks[f.fingerprint] >= STALE_AFTER]
    stale.sort(key=lambda s: -s["streak"])
    return stale


def _mttr_days(diff, history: list, started: datetime) -> float | None:
    """這次修好的問題,從第一次出現到修好平均幾天。"""
    if not (diff and diff.fixed):
        return None
    ages = []
    for fixed in diff.fixed:
        first = next((when for _id, when, seen in reversed(history) if fixed["fingerprint"] in seen), None)
        if first is not None:
            first = first if first.tzinfo else first.replace(tzinfo=timezone.utc)
            ages.append((started - first).total_seconds() / 86400)
    return round(sum(ages) / len(ages), 1) if ages else None


def _counterexamples(previous_rows: list[dict], mark_details: dict) -> list[str]:
    """上一次被人標成誤報的問題(標題、檔案、理由),給 AI 當反例,避免它再報一樣的。"""
    return [f"{row['title']}({row['file_path']}):{mark_details[row['fingerprint']]['reason']}"
            for row in previous_rows
            if mark_details.get(row["fingerprint"], {}).get("mark") == "false_positive"]


def _ai_parallel(options: "ScanOptions", report: "_Reporter") -> int:
    """AI 審查同時送幾個檔案:照設定,但記憶體不夠時減少(結果相同,只是慢一點)。"""
    note = report.note
    parallel = max(1, int(options.ai_parallel or 1))
    if parallel > 1:
        allowed = memory.safe_workers(parallel, 50 * memory.MB)          # 每個同時送出的檔案大約 50 MB(請求與回覆的文字)
        if allowed < parallel:
            note(f"記憶體不夠同時送 {parallel} 個檔案,這次改成同時 {allowed} 個(結果相同,只是慢一點)。", "warn")
            parallel = allowed
    if parallel > 1:
        note(f"AI 審查同時送出最多 {parallel} 個檔案。每個檔案的審查互不相干,結果仍然照檔案的順序整理,和一個一個送相同。")
    return parallel


def _previous_ai_findings(previous_rows: list[dict], path: str) -> list[Finding]:
    """檔案沒有改時沿用的:上一次這個檔案的 AI 問題。"""
    return [Finding.from_dict(row) for row in previous_rows
            if row["source"] == "ai" and row["file_path"] == path]


def _ai_outcome(outcome: dict, path: str, injected: bool, report: "_Reporter") -> tuple[list[Finding], int]:
    """整理一個檔案的 AI 審查結果:失敗就記一筆「未完成」;反方審查推翻的改列為待確認(規則引擎的結論照樣計入)。
    回傳 (這個檔案的 AI 問題, AI 找到而且確認的問題數)。"""
    note = report.note
    if "error" in outcome:
        exc = outcome["error"]
        note(f"{path}:AI 審查失敗({type(exc).__name__}: {str(exc)[:160]})", "warn", path)
        return [_ai_note("AI-FAIL", "AI 審查未完成", path, f"{type(exc).__name__}: {exc}")], 0
    ai_findings = outcome["findings"]
    suspects = outcome["suspects"]
    if "challenge_error" in outcome:
        # 反方審查沒有完成:AI 的問題沒有經過確認,改列僅供參考(第 2 代;不採用「確認失敗就當成高信心」的做法)
        exc = outcome["challenge_error"]
        for finding in ai_findings:
            if finding.verified:
                finding.verified = False
                finding.message += f"\n反方審查沒有完成({type(exc).__name__}),這個問題沒有經過確認,先列為僅供參考。"
        note(f"{path}:反方審查沒有完成({type(exc).__name__}),AI 找到的問題先列為僅供參考。", "warn", path)
    for position, reason in outcome["refuted"].items():
        suspect = suspects[position]
        reason = str(reason)[:300]
        if suspect.source == "ai":
            suspect.verified = False
            suspect.message += f"\n反方審查認為這可能不是問題:{reason}"
        else:
            # 規則引擎與工具的結論是確定的:AI(可能被程式碼裡的文字騙了)不能讓它不計入評級與門檻,只附上意見
            suspect.message += f"\n反方審查(AI)認為這可能不是問題,但規則引擎的結論照樣計入:{reason}"
    if outcome["refuted"]:
        note(f"{path}:反方審查推翻了 {len(outcome['refuted'])} 個問題,改列為待確認。")
    real = [f for f in ai_findings if f.rule_id.startswith("AI-") and f.verified]
    note(f"{path}:AI 找到 {len(real)} 個問題。" if real else f"{path}:AI 沒有發現問題。",
         "found" if real else "info", path)
    if injected:
        note(f"{path}:這個檔案有想操縱 AI 的文字(AI-INJ001),AI 的結論可能被影響,請人工確認;"
             "規則引擎與工具的結論不受影響。", "warn", path)
    return ai_findings, len(real)


def _changed_lines_focus(lines, untested) -> str:
    """審查重點:這次改過的行要逐行看;其中沒有被實際執行過的,只有 AI 能檢查邏輯。"""
    if not lines:
        return ""
    return ("\n\n審查重點:這個檔案在這次檢測前被修改過,改過的是第 "
            + behaviour_check.ranges(lines) + " 行。請逐行確認這些行的邏輯"
            "(條件有沒有寫反、邊界值、回傳值、例外處理),以及它們和函式其他部分、呼叫它的地方是否一致。"
            + (f"其中第 {behaviour_check.ranges(untested)} 行沒有被任何自動測試執行過,請特別仔細。" if untested else ""))


def _change_diff_focus(path: str, before: str, now: str, risky_lines) -> str:
    """AI 只看改完的程式看不出邊界被改了:把上次檢測時的內容和現在的差異(遮掉機密)一起給它,
    改到判斷或計算的幾行要一行一行回答。"""
    from codereview.ai.redact import mask_sensitive

    context = ""
    difference, _n = mask_sensitive(change_checks.unified(before, now, path))
    if difference:
        context += ("\n\n這個檔案和上一次檢測時相比的改動如下(- 開頭是原本的,+ 開頭是現在的)。"
                    "請逐一判斷每一處改動:改之前和改之後哪一個才是對的?改動有沒有讓條件、邊界、計算、回傳值或例外處理"
                    "和函式的其他部分、函式名稱、註解、呼叫它的地方對不上?只要有一處對不上就回報,並指出行號。\n"
                    + difference)
    if risky_lines:
        context += ("\n\n其中下列幾行改到了程式的判斷或計算,最容易出錯,請一行一行回答「改之後是否正確」:\n"
                    + "\n".join(f"- 第 {item['line']} 行({item['label']}):原本 `{item['before']}`,現在 `{item['after']}`"
                                  for item in risky_lines[:20]))
    return context


def _untested_focus(unrun: list[str]) -> str:
    """審查重點:沒有被任何自動測試執行過的函式,邏輯只有 AI 會檢查。"""
    if not unrun:
        return ""
    return ("\n\n審查重點:下列函式沒有被任何自動測試執行過,它們的邏輯只有你會檢查,請逐一確認"
            "(輸入是空的、None、零、負數、超出範圍時會怎樣;每個分支的回傳值對不對):" + "、".join(unrun) + "。")


def _http_focus(flows: list, path: str) -> str:
    """審查重點(完整檢測):處理外部請求的檔案要檢查身分與權限。"""
    if not any(i.get("kind") == "http" for flow in flows if flow.path == path for i in flow.inputs):
        return ""
    return ("\n\n審查重點:這個檔案處理外部請求。請逐一檢查每個對外的函式:有沒有確認呼叫者的身分;"
            "有沒有確認呼叫者有權限操作這筆資料(例如這張訂單是不是他的)。缺少的話回報為 security 類的問題,"
            "並說明哪個函式、誰可以呼叫、能拿到或改到什麼。")


def _dependency_focus(path: str, graph, by_path: dict, module_path: dict, touched: set[str], sources: dict[str, str],
                      ai_excludes: tuple[str, ...]) -> str:
    """這個檔案沒改,但它匯入的檔案改了:把改過的那幾個檔案(最多 3 個、各前 150 行、遮掉機密)現在的內容附上,
    AI 才看得出呼叫的地方還對不對。被設定擋下不能送 AI 的檔案不附。"""
    from codereview.ai.redact import mask_sensitive

    parts = []
    for dependency in sorted(graph.successors(by_path[path].module)):
        dep_path = module_path.get(dependency)
        if dep_path in touched and not _withheld(dep_path, ai_excludes) and len(parts) < 3:
            body, _counts = mask_sensitive("\n".join(sources[dep_path].splitlines()[:150]))
            parts.append(f"[{dep_path} 目前的內容]\n{body}")
    if not parts:
        return ""
    return ("\n\n這個檔案匯入的下列檔案,在這次檢測前被修改過。請檢查這個檔案使用它們的地方"
            "(函式名稱、參數的個數與順序、回傳值)是否還正確:\n" + "\n\n".join(parts))


def risk_rank_of(changes: dict | None) -> dict[str, int]:
    """改動的風險分級換成排序用的名次:高 0、中 1、低 2;沒改的檔案不在裡面。"""
    tiers = ((changes or {}).get("riskTiers") or {}).get("files") or []
    rank = {"high": 0, "medium": 1, "low": 2}
    return {f["path"]: rank[f["tier"]] for f in tiers if isinstance(f, dict) and f.get("tier") in rank}


def ai_order(code_files: list, risk_rank: dict[str, int]) -> list:
    """送給 AI 的順序:高風險的改動、中風險、低風險,其他照原本的順序(穩定排序)。"""
    if not risk_rank:
        return code_files
    return sorted(code_files, key=lambda f: risk_rank.get(f.path, 3))


def _ai_egress(reviewer, provider, withheld: list[str], reused: int, ordered) -> dict:
    """送出紀錄:送到哪裡、會不會離開這台電腦、送了哪些檔案、哪些被設定擋下、幾個沿用上次的結果。
    ordered 不是 None(同時送出的模式)時,送出的清單照檔案的順序列,不照回來的先後。"""
    if ordered is not None:
        order = {f.path: position for position, f in enumerate(ordered)}
        reviewer.egress["paths"].sort(key=lambda p: order.get(p, len(order)))
    return {**reviewer.egress, "provider": provider.name, "model": provider.model,
            "destination": _destination(provider), "leavesMachine": _leaves_machine(provider),
            "withheld": withheld[:200], "withheldTotal": len(withheld), "reused": reused,
            "paths": reviewer.egress["paths"][:300]}


def _ai_blocked(path: str, options: "ScanOptions") -> bool:
    """專案設定不讓這個檔案送給 AI:路徑被排除,或是指定了只送哪些檔案而它不在裡面。"""
    return _withheld(path, options.ai_excludes) or bool(options.ai_only and path not in options.ai_only)


def _over_cap(options: "ScanOptions", usage) -> bool:
    """設了 AI 費用上限,而且已經花到了。"""
    return bool(options.cost_cap_usd) and usage.cost_usd >= options.cost_cap_usd


def _ai_intro(provider, mode: str, adversarial: bool) -> str:
    """AI 審查開始時的說明:用哪個 AI、每個檔案附上什麼。"""
    if mode not in DEEP_MODES:
        extra = "。"
    else:
        extra = ",深度檢測再附上相關模組的函式" + (",並做反方審查。" if adversarial else "。")
    return f"使用 {provider.name} 的 {provider.model}。每個檔案都附上它的架構位置與資料流" + extra


def _ai_summary(reviewed: int, reused: int, found: int, cost_usd: float, capped: bool) -> str:
    """AI 審查的結論:審查了幾個、沿用了幾個、找到幾個問題、花了多少。"""
    return (f"AI 審查了 {reviewed} 個檔案"
            + (f",另外 {reused} 個檔案沒有改過,沿用上次的 AI 結果" if reused else "")
            + f";共 {found} 個問題,費用約 US${cost_usd:.2f}。"
            + ("已達費用上限,部分檔案沒有審查。" if capped else ""))


def _compare_previous(findings: list[Finding], previous_rows: list[dict], historic, sources: dict[str, str],
                      unchanged: set[str], tools: dict[str, str], ai_reviewed: set[str], analysis_errors: list[dict],
                      limited: bool, targets, scoped: bool, mark_details: dict, report: "_Reporter") -> DiffResult:
    """和上一次比:新增、還沒處理、復發、修好。這次沒有重新回報、但那段程式沒改(或沒做那項檢查、不在範圍、
    檢查出錯)的問題沿用(diff.carried,套上現在的標記),不算修好。"""
    not_run = {name for name, state in tools.items() if state != "ran"}
    keep = None
    errored = {e["path"] for e in analysis_errors}
    if limited or errored:
        def keep(old: dict) -> bool:
            """沿用上一次的:範圍外的檔案;按模組檢測時,全專案才有意義的檢查;這次有檢查出錯的檔案。"""
            return old["file_path"] in errored or (limited and (
                old["file_path"] not in targets or (scoped and _project_wide(old["rule_id"]))))
    diff = compare(findings, previous_rows, historic,
                   sources=sources, unchanged=unchanged, not_run=not_run, ai_reviewed=ai_reviewed, keep=keep)
    for carried in diff.carried:
        carried.mark = mark_details.get(carried.fingerprint, {}).get("mark", "")
    if diff.carried:
        report.note(f"上次的 {len(diff.carried)} 個問題這次沒有被重新回報,但那段程式沒有改(或這次沒有做那項檢查、"
                    "或不在這次的範圍),不算修好,仍然列為還沒處理。")
    return diff


def _lost_checks(before_tools: dict[str, str], tools: dict[str, str]) -> list[str]:
    """上次有執行、這次沒有的檢查(工具被移除、這次改用快速檢測所以沒有 AI……)。專案自己的測試不算。"""
    return [("AI 審查" if name == "ai" else TOOL_LABELS.get(name, name)) for name in sorted(before_tools)
            if before_tools[name] == "ran" and tools.get(name) != "ran" and name != "tests"]


def _summary_facts(project: str, health: float, previous_info, current: list[Finding], gate: dict, cycles: int,
                   flows: list, diff, weighted: dict[str, float]) -> dict:
    """給 AI 寫總結的資料:分數、各嚴重度的數量、門檻、最嚴重的幾個問題、問題最多的檔案。"""
    return {
        "project": project, "health": health,
        "previous_health": previous_info["health_score"] if previous_info else "無",
        "counts": {s.value: sum(1 for f in current if f.severity == s) for s in Severity},
        "total": len(current), "gate": gate, "cycles": cycles,
        "tainted": sum(1 for fl in flows if fl.tainted), "diff": _counted_diff(diff, current) if diff else None,
        "top": _top_findings(current),
        "files": [{"path": p, "score": round(s, 1), "count": sum(1 for f in current if f.file_path == p)}
                  for p, s in sorted(weighted.items(), key=lambda kv: -kv[1])[:6]],
    }


def _counted_diff(diff, current: list[Finding]) -> dict[str, int]:
    """摘要裡「和上次比」的數字:只算和總數同一批的問題(確認的、沒有標記的),
    不然同一頁上「共有 28 個待處理」旁邊會寫「還有 35 個沒處理」(多算了僅供參考的推測與已標記的)。"""
    kept = {id(f) for f in current}

    def n(items: list[Finding]) -> int:
        return sum(1 for f in items if id(f) in kept)

    return {"new": n(diff.new), "persisting": n(diff.persisting) + n(diff.carried), "reappeared": n(diff.reappeared),
            "fixed": len(diff.fixed), "carried": n(diff.carried)}


def _top_findings(current: list[Finding], limit: int = 12) -> list[dict]:
    """總評「建議的處理順序」的材料:嚴重的先;一樣嚴重時正式程式先、測試與樣本(tests/、fixtures/)後。
    同一個檔案、同一條規則、同一個標題的合成一項,記下每一行與次數(不然同一句話會連列三次)。"""
    from codereview.trust.reach import is_test_code

    ordered = sorted(current, key=lambda f: (-f.severity.weight, is_test_code(f.file_path), f.file_path, f.line_start))
    groups: dict[tuple, dict] = {}
    for f in ordered:
        key = (f.file_path, f.rule_id, f.title)
        if key not in groups:
            if len(groups) >= limit:
                continue
            groups[key] = {"severity": f.severity.label, "file": f.file_path, "line": f.line_start, "title": f.title,
                           "rule": f.rule_id, "lines": [], "count": 0}
        group = groups[key]
        group["count"] += 1
        if f.line_start and f.line_start not in group["lines"]:
            group["lines"].append(f.line_start)
    for group in groups.values():
        group["lines"].sort()
    return list(groups.values())


def _compare_text(diff, previous_id, health: float, gate: dict) -> str:
    """比較差異這個階段的結論。"""
    if diff:
        text = (f"和第 {previous_id} 次檢測比:新增 {len(diff.new)} 個,還沒處理 {len(diff.persisting)} 個,"
                f"復發 {len(diff.reappeared)} 個,已修好 {len(diff.fixed)} 個。")
    else:
        text = "這是第一次檢測,沒有可以比較的對象。"
    return text + f"健康分數 {health:g},品質門檻:{gate['label']}。"


def _dataflow_rows(flows: list, previous_extra: dict, targets, limited: bool) -> list[dict]:
    """存下來的資料流(最多 MAX_FLOWS 筆);只檢查一部分時,範圍外的檔案沿用上一次的。"""
    kept = [row for row in previous_extra.get("dataflow", []) if row.get("path") not in targets] if limited else []
    return ([fl.to_dict() for fl in flows] + kept)[:MAX_FLOWS]


def _project_has(traits: set[str], has_tables: bool, git_available: bool) -> list[str]:
    """這個專案有哪些東西(決定哪些頁面有內容):偵測到的特徵,加上資料表、可以用的 git。"""
    return sorted((traits - {"git"}) | ({"tables"} if has_tables else set()) | ({"git"} if git_available else set()))


def _ai_reviewed_list(ai_reviewed: set[str], reusable: set[str], code_files: list, previous_extra: dict, targets,
                      limited: bool) -> list[str]:
    """有 AI 結果的檔案:這次審查的、沿用上次的;只檢查一部分時,範圍外上一次審查過的也算。"""
    outside = (set(previous_extra.get("aiReviewed", [])) - targets) if limited else set()
    return sorted(ai_reviewed | (reusable & {f.path for f in code_files}) | outside)


def _risk_map(code_files: list, complexity: dict[str, int], graph, by_path: dict, changes, touched: set[str],
              weighted: dict[str, float], current: list[Finding], reach) -> list:
    """風險地圖:每個程式檔的大小、複雜度、被多少模組依賴、這次有沒有改、問題輕重,配上測試走到多少。"""
    def dependents(path: str) -> int:
        module = by_path[path].module if path in by_path else None
        return graph.in_degree(module) if module is not None and module in graph else 0

    return reach_check.risk([
        {"path": f.path, "python": f.language == "python", "loc": f.loc, "complexity": complexity.get(f.path, 0),
         "dependents": dependents(f.path),
         "changed": changes is not None and f.path in touched, "weighted": weighted.get(f.path, 0.0),
         "findings": sum(1 for x in current if x.file_path == f.path)} for f in code_files], reach)


def _audit_egress(store: Store, root: Path, scan_id: int, ai_egress: dict) -> None:
    """有檔案送給 AI 時記一筆稽核:送到哪裡、哪個模型、幾個檔案、多少位元組、遮掉幾處、擋下幾個。"""
    if ai_egress["files"]:
        store.audit("ai_egress", root, scan=scan_id, destination=ai_egress["destination"], model=ai_egress["model"],
                    files=ai_egress["files"], bytes=ai_egress["bytes"], masked=ai_egress["masked"],
                    withheld=ai_egress["withheldTotal"])


def _python_linter(name: str, run, root: Path, runner: Runner, python_files: list, ahead) -> tuple[list[Finding], str]:
    """ruff 或 bandit:有 Python 檔而且裝了才跑(結果在先啟動的那一批裡拿)。測試程式裡的 assert 是正常寫法,
    bandit 的 B101 不算。回傳 (問題, 這個工具的狀態)。"""
    if not (python_files and importlib.util.find_spec(name) is not None):
        return [], "skipped"
    produced = ahead.result(name, lambda: run(root, runner))
    if name == "bandit":
        produced = [f for f in produced if not (f.rule_id == "B101" and hygiene.is_test_path(f.file_path))]
    return produced, "ran"


def _optional_tool(name: str, run, root: Path, runner: Runner, ahead, skip_tools: set[str], scoped: bool):
    """選用的外部工具(semgrep、gitleaks……):被環境變數略過、或按模組檢測(全專案的工具不跑,上一次的結果沿用)時跳過。
    回傳 (問題, 這個工具的狀態)。"""
    if name in skip_tools or scoped:
        return [], "skipped"
    return ahead.result(name, lambda: run(root, runner))


def _size_checks(parsed: list, targets, sources: dict[str, str]) -> list[Finding]:
    """範圍內、解析成功的 Python 檔:過長的函式與過大的檔案。"""
    found: list[Finding] = []
    for p in parsed:
        check_cancel()
        if p.path in targets and p.path in sources and not p.error and p.path.endswith(".py"):
            found += extra_checks.size_findings(p, len(sources[p.path].splitlines()))
    return found


def _deep_pass(guarded, python_files: list, sources: dict[str, str], by_path: dict) -> tuple[list[Finding], list[dict]]:
    """第四批檢查(難讀的函式、執行不到的程式、沒人用的程式、例外處理、上傳、身分檢查……)逐檔做,
    再用收集到的對外路由檢查身分驗證。回傳 (問題, 路由)。"""
    found: list[Finding] = []
    routes: list[dict] = []
    for f in python_files:
        check_cancel()
        found_deep, file_routes = guarded("深入檢查", f.path, ([], []), deep_checks.python_findings,
                                          f.path, sources[f.path], by_path[f.path].module if f.path in by_path else f.path)
        found += found_deep
        routes += file_routes
    found += deep_checks.auth_findings(routes)
    return found, routes


_PROJECT_TEST_TEXT = {
    "none": "專案的測試:沒有收集到任何測試。", "timeout": "專案的測試:沒有在時限內跑完。",
    "unavailable": "專案的測試:沒有執行(這個環境沒有 pytest,或指定的指令無法啟動)。",
}


def _project_tests(root: Path, options: "ScanOptions", scoped: bool, files_all: list, sources: dict[str, str],
                   steps: int, report: "_Reporter") -> tuple[list[Finding], dict, str]:
    """在副本上執行專案自己的測試(規則看不出來的邏輯錯誤要靠它)。按模組檢測、或專案沒有測試時不跑。
    回傳 (問題, 測試結果, 工具狀態)。"""
    result = {"state": "off", "passed": 0, "failed": 0, "errors": 0, "seconds": 0.0, "failures": []}
    if not (options.run_tests and not scoped
            and (options.test_command.strip() or ci_checks.has_tests([f.path for f in files_all]))):
        if options.run_tests:
            result["state"] = "none"
        return [], result, "skipped"
    report.item("在副本上執行專案自己的測試", steps, steps)
    produced, result = ci_checks.run_project_tests(root, sources, command=options.test_command, python=options.test_python)
    state = result["state"]
    text = {"passed": f"專案的測試:{result['passed']} 個全部通過。",
            "failed": f"專案的測試:{result['failed']} 個失敗,{result['passed']} 個通過。",
            "broken": f"專案的測試:{result['errors']} 個跑不起來。", **_PROJECT_TEST_TEXT}[state]
    if result.get("missing"):
        text += f"缺少套件:{'、'.join(result['missing'])}。"
    report.note(text, "found" if state in ("failed", "broken", "timeout") else "info")
    return produced, result, "ran" if state in ("passed", "failed", "broken") else "failed"


def _sql_tables(files_all: list, sources: dict[str, str]) -> list:
    """SQL 檔裡建立的資料表。"""
    tables: list = []
    for f in files_all:
        check_cancel()
        if f.language == "sql":
            tables += dbschema.parse_sql(f.path, sources[f.path])
    return tables


def _table_notes(tables: list[dict], report: "_Reporter") -> None:
    """每張資料表一行說明;沒有主鍵的標成發現問題。"""
    for table in tables:
        report.note(f"資料表 {table['name']}:{len(table['columns'])} 個欄位,來源 {table['path']}"
                    + ("" if table["hasPk"] else ",沒有主鍵"), "info" if table["hasPk"] else "found")


def _in_project(findings: list[Finding], sources: dict[str, str], root: Path, excludes: tuple[str, ...] = ()) -> list[Finding]:
    """問題必須落在被檢測的檔案,或專案裡真的存在的檔案(requirements.txt、各種 lock 檔);路徑不能往上跳出專案。
    第 29 代:程式檔卻不在被檢測的檔案裡(安裝好的第三方套件、備份、專案設定排除的資料夾),外部工具(Bandit、Ruff…)
    自己走整個資料夾找到的也不算:真實專案裡一個 .work/…/site-packages 就有上萬個。"""
    from codereview.discovery import Scope, language_of

    scope = Scope(excludes)

    def keep(f: Finding) -> bool:
        if f.file_path in sources:
            return True
        if not f.file_path or ".." in f.file_path or not (root / f.file_path).is_file():
            return False
        if scope.path_excluded(root, f.file_path):  # 第 38 代:.claude/worktrees、.work 這類資料夾裡的相依清單也不算
            return False
        return language_of(root / f.file_path) is None or f.file_path.rsplit("/", 1)[-1].lower() in _MANIFEST_NAMES

    return [f for f in findings if keep(f)]


# 有語言對應、但會被套件檢查報在上面的檔案:套件宣告(第 23 代)與 Dockerfile 這類一定要留著
_MANIFEST_NAMES = {"package.json", "composer.json", "pubspec.yaml", "go.mod", "cargo.toml", "gemfile", "mix.exs", "pipfile"}


def _later_checks(root: Path, guarded, files: list, python_files: list, python_all: list, code_files: list, code_all: list,
                  parsed: list, graph, sources: dict[str, str], by_path: dict, scoped: bool, options: "ScanOptions",
                  tools: dict[str, str]) -> tuple[list[Finding], dict]:
    """程式碼衛生之後的那一長串檢查:衛生、邏輯、資料量、上線風險、深入檢查、供應鏈、權限與分層、授權、
    專案自己的規則、CI。按模組檢測時,只有全專案才有意義的檢查不做。各檢查的狀態寫進 tools。
    回傳 (問題, 專案的整體數字)。"""
    found: list[Finding] = _hygiene_per_file(files, sources)
    if not scoped:
        found += hygiene.duplicate_findings({f.path: sources[f.path] for f in code_all
                                             if not hygiene.is_test_path(f.path)})
        found += hygiene.missing_tests([f.path for f in code_all])
    module_of = lambda f: (by_path[f.path].module if f.path in by_path else f.path,)  # noqa: E731 - 逐檔檢查的第三個參數:模組名稱
    found += _each_file(guarded, "邏輯", python_files, logic_checks.logic_findings, sources, more=module_of)
    tools["logic"] = "ran" if python_files else "skipped"
    # 資料一多就會變慢或卡住的寫法(Python 的迴圈、QML 的畫面)
    qml_files = [f for f in files if f.language == "qml"]
    found += _each_file(guarded, "資料量", python_files, scale_checks.python_findings, sources, more=module_of)
    found += _each_file(guarded, "資料量", qml_files, scale_checks.qml_findings, sources)
    tools["scale"] = "ran" if python_files or qml_files else "skipped"
    # 上線之後才會出事的寫法(三組專家五輪討論決定)
    found += _each_file(guarded, "上線風險", python_files, prod_checks.python_findings, sources, more=module_of)
    if not scoped:
        found += prod_checks.log_rotation_findings({f.path: sources[f.path] for f in python_all})
    tools["production"] = "ran" if python_files else "skipped"
    more_found, project_metrics = _deeper_checks(root, guarded, python_files, python_all, code_files, code_all, parsed,
                                                 graph, sources, by_path, scoped, options, tools, module_of)
    return found + more_found, project_metrics


def _deeper_checks(root: Path, guarded, python_files: list, python_all: list, code_files: list, code_all: list,
                   parsed: list, graph, sources: dict[str, str], by_path: dict, scoped: bool, options: "ScanOptions",
                   tools: dict[str, str], module_of) -> tuple[list[Finding], dict]:
    """第四、五批檢查與 CI:深入檢查、供應鏈、權限與分層、授權、專案自己的規則、專案的整體數字、CI 設定。"""
    # 第四批檢查:難讀的函式、執行不到的程式、沒人用的程式、套件宣告、例外處理、上傳、身分檢查、正規表示式、並行
    found, routes = _deep_pass(guarded, python_files, sources, by_path)
    if scoped:
        tools["supply"] = "skipped"
    else:
        supply_findings, tools["supply"] = _project_wide_deep(root, sources, python_all)
        found += supply_findings
    # 第五批:大量指派、越權取資料、分層、授權、專案自己的規則
    found += _each_file(guarded, "權限與分層", python_files, more_checks.python_findings, sources, more=module_of)
    found += more_checks.layer_findings(_layer_edges(parsed, graph), sources)
    if not scoped:
        found += more_checks.license_findings(root)
    if options.history_secrets:                              # 第 18 代的突變,第 25 代轉正:git 歷史裡刪掉的金鑰
        found += [] if scoped else guarded("git 歷史裡的金鑰", "", [], history_secrets.history_findings, root)
        tools["history-secrets"] = "skipped" if scoped else "ran"
    if options.custom_rules:
        found += more_checks.custom_findings([dict(r) for r in options.custom_rules], {f.path: sources[f.path] for f in code_files})
    tools["custom"] = "ran" if options.custom_rules else "skipped"
    tools["deep"] = "ran" if python_files else "skipped"
    project_metrics = deep_checks.project_metrics({f.path: sources[f.path] for f in python_all})
    project_metrics["routes"] = len(routes)
    project_metrics["routesProtected"] = sum(1 for r in routes if r["auth"])
    if not scoped:
        found += ci_checks.pipeline_findings(root, [f.path for f in code_all])
    return found, project_metrics


def _layer_edges(parsed: list, graph) -> list[tuple[str, str]]:
    """匯入關係換成檔案路徑(兩端都是解析過的檔案才算),給分層檢查用。"""
    path_of_module = {p.module: p.path for p in parsed}
    return [(path_of_module[a], path_of_module[b]) for a, b in graph.edges() if a in path_of_module and b in path_of_module]


def _score_and_gate(findings: list[Finding], diff, files: list, cycles: list, options: "ScanOptions", previous_info,
                    previous_extra: dict, tools: dict[str, str], self_check: dict):
    """可信度分級、健康分數、分數明細與品質門檻。專案可以設定只算「已確認」與「很可能」的問題
    (「需要人看」的不計入分數與門檻,數量記在明細裡)。回傳 (分級, 門檻設定, 分數, 明細, 少做的檢查, 門檻)。"""
    grades = tiers.grade([f.to_dict() for f in findings])
    policy = normalize_gate(options.gate_policy)
    solid = policy["tiers"] == "solid"

    def scored(items: list[Finding]) -> list[Finding]:
        """算分數與門檻時計入哪些問題:預設全部;專案可以設定只算「已確認」與「很可能」。"""
        return [f for f in items if grades[f.fingerprint]["tier"] != "review"] if solid else items

    loc = sum(f.loc for f in files)
    complex_count = sum(1 for f in findings if f.rule_id == "CPLX002")
    health = health_score(scored(findings), loc, len(cycles), complex_count)
    breakdown = score_breakdown(scored(findings), loc, len(cycles), complex_count)
    breakdown["excludedReview"] = len(counted(findings)) - len(counted(scored(findings)))
    gate_diff = diff
    if diff is not None and solid:
        gate_diff = DiffResult(new=scored(diff.new), persisting=diff.persisting, reappeared=scored(diff.reappeared),
                               fixed=diff.fixed, carried=diff.carried)
    # 上次有執行、這次沒有的檢查(工具被移除、這次改用快速檢測所以沒有 AI……)
    lost_checks = _lost_checks(previous_extra.get("tools", {}), tools)
    gate = evaluate_gate(scored(findings), gate_diff, health,
                         previous_info["health_score"] if previous_info else None,
                         policy=policy, self_check_ok=self_check["ok"], lost_checks=lost_checks)
    return grades, policy, health, breakdown, lost_checks, gate


def _ai_rows_by_file(previous_rows: list[dict]) -> dict[str, list[dict]]:
    """上一次的 AI 問題先依檔案分好:每個沿用的檔案只查自己那一組,不用每個檔案都掃一遍全部。"""
    out: dict[str, list[dict]] = {}
    for row in previous_rows:
        if row["source"] == "ai":
            out.setdefault(row["file_path"], []).append(row)
    return out


def _take_outcome(outcome: dict, path: str, usage: Usage, ai_reviewed: set[str]) -> None:
    """一個檔案的 AI 結果:花掉的用量照算(失敗也算);只有 AI 真的審查完的才算「看過」,
    失敗的檔案上次的 AI 問題要沿用,不能當成已經修好。"""
    for spent in outcome["usages"]:
        usage.add(spent)
    if "error" not in outcome:
        ai_reviewed.add(path)


def _ai_state(attempted: int, ai_reviewed: set[str], reused: int) -> str:
    """AI 審查的狀態:送出的每一個都失敗(也沒有沿用的)就是 failed。"""
    return "failed" if attempted and not ai_reviewed and not reused else "ran"


def _ai_review(*, mode: str, provider: AIProvider, options: "ScanOptions", store: Store, report: "_Reporter", progress,
               findings: list[Finding], usage: Usage, tools: dict[str, str], code_files: list, sources: dict[str, str],
               by_path: dict, by_module: dict, graph, cycles, flows: list, usages: list[dict], previous_rows: list[dict],
               mark_details: dict, reusable: set[str], touched: set[str], touched_lines: dict, blind: dict,
               before_text: dict[str, str], risky: dict, reach, recheck: set[str], module_path: dict,
               guidelines: str = "", risk_rank: dict | None = None):
    """AI 審查:每個檔案附上架構位置、資料流與審查重點送給 AI(深度檢測再做反方審查),
    沒改的檔案沿用上次的結果,被設定擋下的不送,到了費用上限就停。可以同時送好幾個檔案,
    結果仍然照檔案的順序整理。問題直接加進 findings,用量加進 usage。
    回傳 (沿用上次結果的檔案數, 是否到了費用上限, 這次審查的檔案, 送出紀錄)。"""
    item, note, conclude = report.item, report.note, report.conclude
    withheld: list[str] = []
    reused = 0
    ai_found = 0
    capped = False
    ai_reviewed: set[str] = set()
    progress("AI 審查")
    note(_ai_intro(provider, mode, options.adversarial))
    reviewer = AIReviewer(provider, cache=store.ai_cache, language=options.ai_language)
    reviewer.guidelines = guidelines
    counterexamples = _counterexamples(previous_rows, mark_details)
    # 改動的風險分級排在前面(第 4 代):到了費用上限時,先審過的是高風險的改動,不是剛好排在前面的檔案
    reviewable = ai_order(code_files, risk_rank or {})
    if risk_rank:
        high = sum(1 for rank in risk_rank.values() if rank == 0)
        if high:
            note(f"有 {high} 個高風險的改動,先送給 AI 審查(到了費用上限時,它們已經先審過)。")
    parallel = _ai_parallel(options, report)

    def sendable(path: str) -> bool:
        """這個檔案這次要不要真的送給 AI(不是被設定擋下、也不是沿用上次結果)。"""
        return not (_ai_blocked(path, options) or path in reusable)

    def prepare(path: str) -> tuple[list, str]:
        """要給 AI 的內容:規則引擎在這個檔案找到的問題,以及這個檔案的上下文與審查重點。只讀資料,不改任何東西。"""
        rule_findings = [f for f in findings if f.file_path == path]
        module = by_path[path].module if path in by_path else ""       # 不在 by_path 的檔案:沒有模組的上下文
        context = _context_for(module, graph, by_module, deep=mode in DEEP_MODES,
                               cycles=cycles, flows=flows, usages=usages)
        context += _changed_lines_focus(touched_lines.get(path), blind.get(path))
        if path in before_text and path in touched:
            context += _change_diff_focus(path, before_text[path], sources[path], risky.get(path))
        context += _untested_focus(reach_check.never_in(reach, path))
        if mode == "full":
            context += _http_focus(flows, path)
        if path in recheck:
            context += _dependency_focus(path, graph, by_path, module_path, touched, sources, options.ai_excludes)
        return rule_findings, context

    def ask(path: str, rule_findings: list, context: str) -> dict:
        """問 AI(以及深度檢測的反方審查)。不碰共用的清單,只回傳結果,所以可以好幾個檔案同時做。

        回傳 {findings, usages, suspects, refuted};出錯時多一個 error(已經花掉的用量仍然在 usages 裡)。
        """
        outcome: dict = {"findings": [], "usages": [], "suspects": [], "refuted": {}}
        try:
            ai_findings, ai_usage = reviewer.review_file(path, sources[path], rule_findings,
                                                         context=context, counterexamples=counterexamples)
            outcome["usages"].append(ai_usage)
            outcome["findings"] = ai_findings
        except Exception as exc:  # noqa: BLE001 - 單一檔案的 AI 失敗不能讓整個檢測中斷
            outcome["error"] = exc
            if getattr(exc, "usage", None) is not None:      # 拒絕、截斷也花了錢:照算,費用上限才準
                outcome["usages"].append(exc.usage)
            return outcome
        if mode in DEEP_MODES and options.adversarial:
            enrich(outcome["findings"], sources, by_path)
            outcome["suspects"] = [f for f in outcome["findings"] if f.verified] + [
                f for f in rule_findings if f.severity != Severity.LOW and f.source != "architecture"]
            try:
                refuted, challenge_usage = extras.challenge(provider, store.ai_cache, path, sources[path], outcome["suspects"])
                outcome["usages"].append(challenge_usage)
                outcome["refuted"] = refuted
            except Exception as exc:  # noqa: BLE001 - 反方審查失敗:AI 的問題留著,但當成沒確認過(不能預設成立)
                outcome["challenge_error"] = exc
        return outcome

    in_flight: dict[str, tuple] = {}          # 已經送出、還沒整理結果的檔案:路徑 → (執行緒, 放結果的盒子)
    injected = {f.file_path for f in findings if f.rule_id == "AI-INJ001"}   # 有想操縱 AI 的文字的檔案

    def send_ahead(position: int) -> None:
        """同時送出的模式:從第 position 個檔案開始,把接下來要送的檔案先送出去,最多 parallel 個同時在路上。
        已經到達費用上限就不再送新的。"""
        import threading

        for later in reviewable[position:]:
            if len(in_flight) >= parallel or _over_cap(options, usage):
                return
            if later.path in in_flight or not sendable(later.path):
                continue
            box: dict = {}
            prepared = prepare(later.path)
            thread = threading.Thread(target=lambda box=box, path=later.path, prepared=prepared: box.update(ask(path, *prepared)),
                                      name="ai-review", daemon=True)
            in_flight[later.path] = (thread, box)
            thread.start()

    attempted = 0                                    # 真的送出(不是沿用、不是排除)的檔案數
    previous_ai = _ai_rows_by_file(previous_rows)
    for index, source_file in enumerate(reviewable, 1):
        check_cancel()
        path = source_file.path
        if _ai_blocked(path, options):
            # 專案設定指定這個路徑不能送給 AI:規則引擎已經檢查過,這裡直接跳過
            withheld.append(path)
            continue
        if path in reusable:
            # 檔案和上次一模一樣:沿用上次的 AI 結果。AI 每次的說法不一定相同,重問只會讓同一份程式
            # 得到不同的問題清單(看起來像「修好了幾個、又多了幾個」),也白花費用。
            item(f"沿用上次的 AI 結果(檔案沒有改):{path}", index, len(reviewable), path)
            kept = _previous_ai_findings(previous_ai.get(path, []), path)
            findings += kept
            reused += 1
            ai_found += sum(1 for f in kept if f.verified)
            continue
        if _over_cap(options, usage) and path not in in_flight:
            # 已經送出去的(同時送出的模式)錢已經花了,結果照用;還沒送的從這裡停
            capped = True
            findings.append(_ai_note("AI-CAP", "已達 AI 費用上限,其餘檔案未審查", path,
                                     f"AI 費用達到設定的上限 US${options.cost_cap_usd:g},"
                                     f"第 {index} 個檔案起({len(reviewable) - index + 1} 個)沒有送 AI 審查。"))
            break
        progress(f"AI 審查 {index}/{len(reviewable)}:{path}")
        item(f"AI 正在審查 {path}", index, len(reviewable), path)
        attempted += 1
        if parallel > 1:
            send_ahead(index - 1)
            thread, outcome = in_flight.pop(path)
            thread.join()
        else:
            outcome = ask(path, *prepare(path))
        _take_outcome(outcome, path, usage, ai_reviewed)
        ai_findings, real_count = _ai_outcome(outcome, path, path in injected, report)
        ai_found += real_count
        findings += ai_findings
    enrich(findings, sources, by_path)
    tools["ai"] = _ai_state(attempted, ai_reviewed, reused)
    ai_egress = _ai_egress(reviewer, provider, withheld, reused, reviewable if parallel > 1 else None)
    if withheld:
        note(f"依專案設定,{len(withheld)} 個檔案沒有送給 AI。")
    conclude(_ai_summary(len(ai_reviewed), reused, ai_found, usage.cost_usd, capped))
    return reused, capped, ai_reviewed, ai_egress


def _rule_engine(*, root, runner, options, progress, report, findings, tools, files, files_all, python_files,
                 python_all, code_files, code_all, kinds, parsed, by_path, graph, targets, scoped, sources,
                 guarded, precomputed):
    """規則引擎:先確認檢查引擎真的在運作,再依序跑每個工具與逐檔檢查(外部工具與逐檔檢查先同時開始,
    結果仍照原本的順序拿),最後跑專案自己的測試與選用工具。問題直接加進 findings,各工具的狀態寫進 tools。
    回傳 (自我檢查, 每個檔案的複雜度, 逐檔檢查的子行程數, 專案的整體數字, 專案自己的測試結果)。"""
    item, note, conclude, tool_note = report.item, report.note, report.conclude, report.tool_note
    skip_tools = {name.strip() for name in os.environ.get("CODEREVIEW_SKIP_TOOLS", "").split(",") if name.strip()}
    progress("規則引擎檢測")
    # 先確認檢查引擎真的在運作:工具壞掉時最怕的是「看起來像問題變少了」
    self_check = _self_check(report)
    rule_start = len(findings)
    purposes = {"ruff": "常見錯誤與陷阱", "bandit": "Python 資安問題", "radon": "函式複雜度",
                "secrets": "寫死的密碼與金鑰", "size": "過長的函式與過大的檔案",
                "deps": "沒有鎖定版本的套件", "jsbasic": "JavaScript 與 TypeScript 的危險寫法",
                "semgrep": "跨語言的資安與錯誤模式", "gitleaks": "金鑰外洩",
                "pip-audit": "Python 套件的已知漏洞", "eslint": "JavaScript 與 TypeScript 的錯誤",
                "npm-audit": "npm 套件的已知漏洞", "patterns": "各語言的危險寫法",
                "config": "容器與部署設定檔", "hygiene": "衝突標記、重複程式碼、TODO、測試、SQL 檔",
                "osv-scanner": "各語言相依套件的已知漏洞", "cppcheck": "C 與 C++ 的錯誤",
                "gosec": "Go 的資安問題", "brakeman": "Rails 的資安問題", "mypy": "Python 的型別錯誤"}
    TOOL_LABELS.update({"size": "函式與檔案長度", "deps": "套件版本檢查", "jsbasic": "JS/TS 基本檢查",
                        "eslint": "ESLint", "npm-audit": "npm audit", "patterns": "危險寫法規則",
                        "config": "設定檔檢查", "hygiene": "程式碼衛生", "osv-scanner": "OSV-Scanner",
                        "cppcheck": "cppcheck", "gosec": "gosec", "brakeman": "Brakeman", "mypy": "mypy"})
    script_files = [f for f in files if f.language in ("javascript", "typescript")]
    rule_steps = 20

    def begin(name: str, position: int) -> int:
        item(f"執行 {TOOL_LABELS.get(name, name)},檢查:{purposes[name]}", position, rule_steps)
        return len(findings)

    def only_for(languages: tuple[str, ...], run):
        """專案裡沒有對應語言的檔案時,不啟動那個工具。"""
        return run if any(f.language in languages for f in files) else (lambda root, runner: ([], "skipped"))

    optional = [("semgrep", external.run_semgrep), ("gitleaks", external.run_gitleaks),
                ("pip-audit", external.run_pip_audit),
                ("eslint", only_for(("javascript", "typescript"), extra_checks.run_eslint)),
                ("npm-audit", extra_checks.run_npm_audit),
                ("osv-scanner", more_tools.run_osv),
                ("cppcheck", only_for(("c", "cpp"), more_tools.run_cppcheck)),
                ("gosec", only_for(("go",), more_tools.run_gosec)),
                ("brakeman", only_for(("ruby",), more_tools.run_brakeman)),
                ("mypy", only_for(("python",), more_tools.run_mypy))]
    # 外部的檢查工具同時啟動:它們各自是另一個程式、只讀專案的檔案、彼此無關。這裡先全部開始跑,
    # 下面仍然照原本的順序一個一個拿結果、寫紀錄,所以問題清單的內容與順序和一個一個跑完全一樣,只是不用排隊等。
    ahead = _start_tools(root, runner, python_files, optional, skip_tools, scoped, report)
    # 逐檔的檢查(純 Python)同時分給幾個子行程先算;外部工具跑的時候不用乾等。下面照原本的順序拿結果
    calls_of = _plan_file_checks(python_files, files, kinds, by_path)
    file_workers = file_pool.workers_for(len(calls_of))
    if file_workers > 1:
        precomputed.start([(path, sources[path], calls) for path, calls in calls_of.items() if path in sources], file_workers)
        note(f"逐檔的檢查分給 {file_workers} 個子行程同時算(檔案多);結果照原本的順序合併,和一個一個算相同。")
    for position, (name, run) in enumerate((("ruff", run_ruff), ("bandit", run_bandit)), 1):
        begin(name, position)
        produced, tools[name] = _python_linter(name, run, root, runner, python_files, ahead)
        findings += produced
        tool_note(name, len(produced))
    before_count = begin("radon", 3)
    found_complexity, complexity = _complexity_checks(guarded, python_files, sources)
    findings += found_complexity
    tools["radon"] = "ran" if python_files else "skipped"
    tool_note("radon", len(findings) - before_count)
    before_count = begin("secrets", 4)
    # 想操縱 AI 的文字(提示注入)在 AI 審查之前就標出來,AI 也會在「規則引擎已發現的問題」裡看到它
    findings += _each_file(guarded, "機密資訊", files, secret_findings, sources, also=("提示注入", injection_findings))
    tools["secrets"] = "ran"
    tool_note("secrets", len(findings) - before_count)
    begin("size", 5)
    size_found = _size_checks(parsed, targets, sources)
    findings += size_found
    tools["size"] = "ran" if python_files else "skipped"
    tool_note("size", len(size_found))
    before_count = begin("deps", 6)
    dependency_found, tools["deps"] = _dependency_checks(root, guarded, scoped)
    findings += dependency_found
    tool_note("deps", len(findings) - before_count)
    before_count = begin("jsbasic", 7)
    findings += _each_file(guarded, "JavaScript 基本檢查", script_files, extra_checks.javascript_findings, sources)
    tools["jsbasic"] = "ran" if script_files else "skipped"
    tool_note("jsbasic", len(findings) - before_count)
    before_count = begin("patterns", 8)
    # 不安全的預設值(第 3 代,參考 Trail of Bits 的 insecure-defaults 與 sharp-edges)跟著危險寫法一起做
    findings += _each_file(guarded, "危險寫法", code_files, patterns.pattern_findings, sources, more=lambda f: (f.language,),
                           also=("不安全的預設值", insecure_defaults.findings))
    # 設定檔裡的 ${VAR:-預設}(第 4 代)
    findings += _each_file(guarded, "不安全的預設值", _config_files(files), insecure_defaults.findings, sources)
    findings += _script_and_notebook_checks(guarded, files, sources)
    tools["patterns"] = "ran" if code_files else "skipped"
    tool_note("patterns", len(findings) - before_count)
    before_count = begin("config", 9)
    for path, kind in kinds.items():
        check_cancel()
        findings += guarded("設定檔", path, [], config_checks.config_findings, path, sources[path], kind)
    tools["config"] = "ran" if kinds else "skipped"
    tool_note("config", len(findings) - before_count)
    before_count = begin("hygiene", 10)
    later_found, project_metrics = _later_checks(root, guarded, files, python_files, python_all, code_files, code_all,
                                                 parsed, graph, sources, by_path, scoped, options, tools)
    findings += later_found
    tools["hygiene"] = "ran"
    tool_note("hygiene", len(findings) - before_count)

    # 專案自己的測試:規則看不出來的邏輯錯誤,要靠它
    test_findings, project_tests, tools["tests"] = _project_tests(root, options, scoped, files_all, sources, rule_steps, report)
    findings += test_findings

    for position, (name, run) in enumerate(optional, 11):
        begin(name, position)
        extra_findings, tools[name] = _optional_tool(name, run, root, runner, ahead, skip_tools, scoped)
        findings += extra_findings
        tool_note(name, len(extra_findings))
    precomputed.close()
    conclude(f"規則引擎共找到 {len(findings) - rule_start} 個問題。")
    return self_check, complexity, file_workers, project_metrics, project_tests


def _dataflow_and_database(*, root, runner, progress, report, findings, tools, guard, guarded, files_all,
                           python_files, python_all, sources, by_path, summary_paths, file_workers):
    """資料流與資料庫:資料流追蹤、資料表與讀寫的地方(每個檔案都讀,資料庫頁才完整)、拿掉數字組 SQL 的誤報、
    資料庫結構的問題,再讀 git 變更紀錄算熱點。問題直接加進 findings,各項的狀態寫進 tools。
    回傳 (每個函式的資料流, 讀寫資料表的地方, 資料庫結構, git 紀錄)。"""
    note, conclude = report.note, report.conclude
    progress("資料流與資料庫分析")
    flows: list[taint.FunctionFlow] = []
    tables: list[dbschema.Table] = []
    usages: list[dict] = []
    flow_start = len(findings)
    flows, taint_findings = _taint_pass(guard, python_files, python_all, sources, by_path, summary_paths,
                                        file_workers, report)
    findings += taint_findings
    # 專案自己有把關函式、這裡卻沒用(第 2 代 GUARD001):找把關函式要看整個專案,問題只出在這次追到的地方
    own = guarded("專案自己的安全函式", "", [], own_guards.analyze,
                  {f.path: sources[f.path] for f in python_all}, taint_findings)
    # JavaScript、TypeScript 也一樣(第 3 代):沒有資料流追蹤,逐行看危險操作之前有沒有用專案的把關函式
    own += guarded("專案自己的安全函式(JS)", "", [], own_guards_js.analyze,
                   {f.path: sources[f.path] for f in files_all if f.language in ("javascript", "typescript")
                    and f.path in sources}, findings)
    if own:
        note(f"有 {len(own)} 個地方沒有用專案自己的安全函式(專案別處同一類操作都有先處理)。", "found")
    findings += own
    # 資料庫的結構要完整(資料庫頁、外鍵、讀寫的函式),所以每個檔案都讀;問題只留範圍內的(範圍外的在最後沿用上一次)
    orm_tables, usages, db_findings = _database_pass(guarded, python_all, sources, by_path)
    tables += orm_tables
    findings += db_findings
    # 別的工具在「值都先轉成數字才組進 SQL」的那幾行報的 SQL 注入是誤報,拿掉
    _drop_numeric_sql(findings, python_files, sources, report)
    tables += _sql_tables(files_all, sources)
    schema, schema_findings = dbschema.build_schema(tables, usages)
    findings += schema_findings
    tools["taint"] = tools["dbschema"] = "ran" if python_files else "skipped"
    _table_notes(schema["tables"], report)
    history_info = gitinfo.read_history(root, runner)
    tools["git"] = "ran" if history_info["available"] else "skipped"
    note("已讀取 git 變更紀錄,用來計算熱點檔案。" if history_info["available"]
         else "這個資料夾不是 git 儲存庫,熱點只用複雜度和問題密度計算。")
    conclude(f"分析了 {len(flows)} 個函式,{sum(1 for fl in flows if fl.tainted)} 個有未驗證的輸入流到危險操作;"
             f"找到 {len(schema['tables'])} 張資料表;這一項共 {len(findings) - flow_start} 個問題。"
             if python_files else "沒有 Python 檔,跳過。", skipped=not python_files)
    return flows, usages, schema, history_info


def _checked_root(root: Path | str, mode: str) -> Path:
    """檢測的資料夾要存在、檢測方式要是認得的。回傳完整路徑。"""
    root = Path(root).resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"找不到資料夾:{root}")
    if mode not in MODES:
        raise ValueError(f"未知的檢測模式:{mode}")
    return root


def _weighted_by_file(current: list[Finding]) -> dict[str, float]:
    """每個檔案的問題輕重加總(嚴重度的權重)。"""
    weighted: dict[str, float] = defaultdict(float)
    for f in current:
        weighted[f.file_path] += f.severity.weight
    return weighted


def _hotspot_rows(files: list, complexity: dict[str, int], history_info: dict, weighted: dict[str, float]) -> list:
    """熱點:大小、複雜度、改了幾次(git)、問題輕重、主要作者。"""
    return gitinfo.hotspots([
        {"path": f.path, "loc": f.loc, "complexity": complexity.get(f.path, 0),
         "churn": history_info["churn"].get(f.path, 0), "weighted": weighted.get(f.path, 0.0),
         "author": history_info["authors"].get(f.path, "")} for f in files])


def _by_directory(current: list[Finding]) -> list[dict]:
    """問題最多的 12 個資料夾,各有幾個問題(根目錄的檔案算在「(根目錄)」)。"""
    counts = Counter((f.file_path.rsplit("/", 1)[0] if "/" in f.file_path else "(根目錄)") for f in current)
    return [{"path": d, "count": n} for d, n in counts.most_common(12)]


def _verify_read_only(root: Path, before: dict, report: "_Reporter") -> list[str]:
    """檢測前後重新算每個檔案的雜湊值,確認檢測沒有改到專案(被別的程式改了要講)。回傳被改的檔案。"""
    report.item(f"重新計算 {len(before)} 個檔案的雜湊值,確認沒有被修改", 1, 2)
    changed = verify_unchanged(root, before)
    if not changed:
        report.note(f"檢測前後 {len(before)} 個檔案的內容完全相同。", "info")
    else:
        report.note(f"有 {len(changed)} 個檔案在檢測期間被其他程式修改:{'、'.join(changed[:5])}", "warn")
    return changed


def _repeat_streaks(streaks: dict[str, int]) -> dict[str, int]:
    """連續兩次以上都還在的問題,各連續幾次。"""
    return {fp: n for fp, n in streaks.items() if n >= 2}


def _scan_context(by_language: dict, mode: str, tools: dict[str, str], changed: list[str], previous_id, provider,
                  traits: set[str], schema: dict, history_info: dict) -> dict:
    """畫面用來決定顯示什麼的背景:語言、檢測方式、工具、是不是第一次、能不能用 AI、專案有哪些東西。"""
    return {
        "languages": sorted(by_language), "mode": mode, "tools": tools, "changed": changed,
        "first_scan": previous_id is None, "ai_ready": provider is not None,
        "has": _project_has(traits, bool(schema["tables"]), history_info["available"]),
        "counts": dict(by_language),
    }


def _scope_record(scope: dict, targets, limited: bool) -> dict:
    """這次檢查的範圍:方式、幾個檔案、是不是只檢查一部分、略過幾個沒問題的檔案與原因。"""
    return {"kind": scope["kind"], "targets": len(targets), "limited": limited, "skippedClean": len(scope["skipped"]),
            "skippedList": sorted(scope["skipped"])[:300], "notes": scope["notes"]}


def _limits(found_symbols: dict, files: list, sources: dict[str, str], flows: list) -> dict:
    """存下來的資料有沒有被截掉:有符號的檔案存了幾個、全部幾個;資料流存了幾筆、全部幾筆。"""
    return {"symbolFiles": len(found_symbols),
            "symbolFilesTotal": sum(1 for f in files if file_symbols.extract(f.path, f.language, sources.get(f.path, ""))),
            "flows": min(len(flows), MAX_FLOWS), "flowsTotal": len(flows)}


def _previous_scan(store: Store, root: Path):
    """上一次的檢測:編號、問題、紀錄;第一次檢測時是 (None, [], None)。"""
    previous_id = store.latest_scan_id(root)
    if previous_id is None:
        return None, [], None
    return previous_id, store.findings_of(previous_id), store.scan_info(previous_id, line_hashes=True)


def _model_id(provider) -> str:
    """記在檢測紀錄裡的 AI(「服務:模型」;沒有 AI 時是空字串)。換了模型就不沿用上次的 AI 結果。"""
    return f"{provider.name}:{provider.model}" if provider is not None else ""


def _ai_skipped_text(mode: str) -> str:
    """不做 AI 審查時的說明:這種檢測方式本來就不做,或是沒有可用的 AI。"""
    return f"{MODE_LABELS[mode]}檢測不做 AI 審查。" if mode not in AI_MODES else "沒有可用的 AI,跳過。"


def _provenance_settings(options: "ScanOptions", disabled: list[dict]) -> dict:
    """出處裡記下的設定:排除的路徑、不送 AI 的路徑、費用上限、反方審查、停用的規則。"""
    return {"excludes": list(options.excludes), "aiExcludes": list(options.ai_excludes),
            "costCap": options.cost_cap_usd, "adversarial": options.adversarial,
            "disabledRules": [d["rule"] for d in disabled]}


def _tool_reuse_note(tool_hits: list[str], report: "_Reporter") -> None:
    """專案的檔案和上次完全一樣時,哪些檢查工具的結果是直接沿用的(沒有重跑)。"""
    if tool_hits:
        report.note(f"專案的檔案和上次完全一樣,{len(set(tool_hits))} 個檢查工具({'、'.join(sorted(set(tool_hits)))})"
                    "的結果直接沿用,沒有重跑。")


def _summary_provider(provider, mode: str, capped: bool):
    """寫總結用的 AI:這種檢測方式有 AI、而且還沒到費用上限才用;否則總結用固定的寫法。"""
    return provider if mode in AI_MODES and not capped else None


def _run_scan(root: Path | str, store: Store, mode: str = "standard",
              provider: AIProvider | None = None, runner: Runner = run_tool,
              progress: Callable[[str], None] = lambda stage: None,
              options: ScanOptions | None = None,
              detail: Callable[[dict], None] | None = None) -> ScanResult:
    """detail 會收到檢測過程的細節,每筆是一個 dict:

    {"type": "item", "text": 正在處理什麼, "done": 第幾個, "total": 共幾個}
    {"type": "note", "text": 說明, "level": "info" | "found" | "warn"}
    {"type": "result", "text": 這個階段的結論, "skipped": 是否跳過}
    """
    root = _checked_root(root, mode)
    options = options or ScanOptions()
    started = datetime.now(timezone.utc)
    tools: dict[str, str] = {}

    report = _Reporter(detail, tools)
    item, conclude = report.item, report.conclude

    (files, skipped_files, sources, python_files, kinds, code_files, parsed, by_path, by_module, by_language,
     findings, runner, tool_hits, before) = _discover_and_parse(root, options, runner, progress, report, detail)

    graph, cycles = _architecture(parsed, findings, progress, report, detail)

    # ---- 這次要檢查哪些檔案(全專案、按模組、略過沒問題的檔案)----
    files_all, python_all, code_all = files, python_files, code_files
    (scope, targets, limited, scoped, files, python_files, code_files, kinds,
     summary_paths) = _apply_scope(root, store, mode, options, files_all, python_all, code_all, kinds, graph, parsed,
                                   by_path, report)

    analysis_errors: list[dict] = []
    precomputed = file_pool.Precomputed()            # 在子行程裡先算好的逐檔檢查(大型專案;見 analyzers/pool.py)

    guard = _Guard(analysis_errors, precomputed, report)
    guarded = guard.run

    self_check, complexity, file_workers, project_metrics, project_tests = _rule_engine(
        root=root, runner=runner, options=options, progress=progress, report=report, findings=findings,
        tools=tools, files=files, files_all=files_all, python_files=python_files, python_all=python_all,
        code_files=code_files, code_all=code_all, kinds=kinds, parsed=parsed, by_path=by_path, graph=graph,
        targets=targets, scoped=scoped, sources=sources, guarded=guarded, precomputed=precomputed)

    _tool_reuse_note(tool_hits, report)
    flows, usages, schema, history_info = _dataflow_and_database(
        root=root, runner=runner, progress=progress, report=report, findings=findings, tools=tools, guard=guard,
        guarded=guarded, files_all=files_all, python_files=python_files, python_all=python_all, sources=sources,
        by_path=by_path, summary_paths=summary_paths, file_workers=file_workers)

    # 問題必須落在被檢測的檔案,或專案裡真的存在的相依套件清單(requirements.txt、各種 lock 檔)
    findings = _in_project(findings, sources, root, options.excludes)
    traits = project_traits(root, files_all, sources)
    enrich(findings, sources, by_path)

    mark_details = store.mark_details(root)
    previous_id, previous_rows, previous_info = _previous_scan(store, root)

    usage = Usage()
    capped = False
    ai_egress = {"files": 0, "calls": 0, "bytes": 0, "masked": {}, "paths": [], "provider": "", "model": "",
                 "destination": "", "leavesMachine": False, "withheld": [], "withheldTotal": 0, "reused": 0}
    reused = 0
    ai_reviewed: set[str] = set()
    ai_model = _model_id(provider)
    previous_extra = (previous_info or {}).get("extra", {})
    (unchanged, reusable, changes, touched, module_path, before_text, risky, outside,
     recheck) = _changes_since(root, store, previous_id, previous_rows, previous_extra, files_all, sources, options,
                               skipped_files, parsed, graph, mode, ai_model)

    # 行為基準:改過的檔案(和匯入它們的檔案)裡的函式,用同樣的模擬資料再執行一次,和基準比
    behaviour_state = _behaviour(root, store, mode, provider, options, sources, files_all, python_files, flows,
                                 previous_extra, targets, limited, touched, module_path, graph, mark_details,
                                 usage, findings, tools, progress, report)

    # 壓力測試:資料量放大時會不會變慢得很快、逾時或當掉(和行為基準一樣在副本上執行;實測以上才做)
    stress_state = _stress(root, options, python_files, python_all, previous_extra, targets, limited, touched,
                           findings, tools, report)

    # 這次改了哪些行,其中哪些被行為比對真的執行到。沒有執行到的行,行為比對對它沒有意義,要明講。
    line_hashes, touched_lines, blind = _changed_line_coverage(changes, touched, python_all, sources, previous_extra,
                                                               tools["behaviour"] == "ran", behaviour_state)
    # 行為比對實際執行到哪些函式。沒有被執行到的,邏輯錯了不會被行為比對發現,要告訴人、也告訴 AI。
    found_symbols, reach = _reach(files_all, python_all, sources, behaviour_state, tools["behaviour"] == "ran", mode,
                                  report)
    if mode in AI_MODES and provider is not None:
        reused, capped, ai_reviewed, ai_egress = _ai_review(
            mode=mode, provider=provider, options=options, store=store, report=report, progress=progress,
            findings=findings, usage=usage, tools=tools, code_files=code_files, sources=sources,
            by_path=by_path, by_module=by_module, graph=graph, cycles=cycles, flows=flows, usages=usages,
            previous_rows=previous_rows, mark_details=mark_details, reusable=reusable, touched=touched,
            touched_lines=touched_lines, blind=blind, before_text=before_text, risky=risky, reach=reach,
            recheck=recheck, module_path=module_path, guidelines=project_guidelines.read(root),
            risk_rank=risk_rank_of(changes))
    else:
        tools["ai"] = "skipped"
        progress("AI 審查")
        conclude(_ai_skipped_text(mode), skipped=True)

    if limited:
        # 範圍外的檔案這次沒有完整檢查:它們的問題一律從上一次沿用(在下面比較差異時),這裡不留半套的結果
        findings = [f for f in findings if f.file_path in targets]
    files, python_files, code_files = files_all, python_all, code_all
    findings = dedupe(findings)
    noise_counts = _apply_noise_filter(findings, options, report)
    findings, suppressed, disabled = _apply_suppressions(findings, sources, options, mark_details, report)

    progress("比較差異")
    item("比對這次和上一次的問題指紋" if previous_id is not None else "計算健康分數與品質門檻", 1, 1)
    diff = None
    if previous_id is not None:
        diff = _compare_previous(findings, previous_rows, store.historic_fingerprints(root, previous_id), sources,
                                 unchanged, tools, ai_reviewed, analysis_errors, limited, targets, scoped,
                                 mark_details, report)
        findings += diff.carried

    # 每個問題是第幾次檢測出現的(存檢測編號;0 代表這一次)。
    # 「新增」只會顯示一次檢測,下一次就變成「還沒處理」;有了這個,過幾次還是查得到它是什麼時候出現的。
    first_seen = _first_seen(diff, findings, previous_extra, store, root, previous_id)

    # 可信度分級:每個問題有多大把握、憑什麼
    grades, policy, health, breakdown, lost_checks, gate = _score_and_gate(
        findings, diff, files, cycles, options, previous_info, previous_extra, tools, self_check)
    loc = sum(f.loc for f in files)
    risk = module_risk(findings, {p.path: p.module for p in parsed})
    cytoscape = to_cytoscape(graph, cycles, risk)

    _gate_warnings(gate, analysis_errors, limited, touched, targets, scoped, files_all, changes, breakdown, report)

    history = store.fingerprint_history(root)
    streaks = _streaks(history, {f.fingerprint for f in findings})
    current = counted(findings)
    stale = _stale(current, streaks)
    mttr_days = _mttr_days(diff, history, started)

    weighted = _weighted_by_file(current)
    hotspot_rows = _hotspot_rows(files, complexity, history_info, weighted)
    directories = _by_directory(current)
    flows.sort(key=lambda fl: (not fl.tainted, fl.path, fl.line))

    facts = _summary_facts(root.name, health, previous_info, current, gate, len(cycles), flows, diff, weighted)
    summary_provider = _summary_provider(provider, mode, capped)
    summary, summary_usage = extras.executive_summary(summary_provider, facts, options.ai_language)
    usage.add(summary_usage)

    conclude(_compare_text(diff, previous_id, health, gate))

    progress("儲存結果")
    changed = _verify_read_only(root, before, report)
    item("寫入檢測紀錄", 2, 2)
    extra = {
        "tools": tools, "gate": gate, "summary": summary, "schema": schema,
        "dataflow": _dataflow_rows(flows, previous_extra, targets, limited),
        "dataflowTotal": len(flows),
        "stale": stale, "streaks": _repeat_streaks(streaks), "mttrDays": mttr_days,
        "archDiff": _architecture_diff(cytoscape, (previous_info or {}).get("graph")),
        "hotspots": hotspot_rows, "authors": history_info["authors"], "gitAvailable": history_info["available"],
        "languages": dict(Counter(f.language for f in files)),
        "directories": directories,
        "costCapped": capped,
        "context": _scan_context(by_language, mode, tools, changed, previous_id, provider, traits, schema, history_info),
        "skipped": skipped_files[:200], "skippedTotal": len(skipped_files),
        "aiModel": ai_model, "aiReviewed": _ai_reviewed_list(ai_reviewed, reusable, code_files, previous_extra, targets, limited),
        "scope": _scope_record(scope, targets, limited),
        "rulesSignature": scope["signature"],
        "analysisErrors": analysis_errors[:200],
        "unchangedFiles": len(unchanged), "reusedAi": reused,
        "changes": changes, "aiRecheck": sorted(recheck), "firstSeen": first_seen,
        "projectTests": project_tests, "lostChecks": lost_checks, "outsideScope": outside,
        "behaviour": behaviour_state, "stress": stress_state, "lineHashes": line_hashes,
        "symbols": found_symbols, "toolsReused": sorted(set(tool_hits)), "metrics": project_metrics, "suppressed": suppressed[:300], "suppressedTotal": len(suppressed), "noise": noise_counts, "noiseFilter": options.noise_filter,
        "limits": _limits(found_symbols, files, sources, flows),
        "reach": reach,
        "riskMap": _risk_map(code_files, complexity, graph, by_path, changes, touched, weighted, current, reach),
        "calls": file_symbols.call_links(found_symbols, sources, _imports_by_path(graph, parsed)),
        "scoreVersion": 2,
        # ---- 讓結果可以被信任的資料 ----
        "selfCheck": self_check,
        "trust": grades, "trustCounts": tiers.summarize(grades, [f.to_dict() for f in findings]),
        "aiEgress": ai_egress,
        "disabledRules": disabled,
        "scoreBreakdown": breakdown,
        "units": units.detect(root, files, sources),
    }
    extra["provenance"] = provenance.collect(
        tools, mode, _provenance_settings(options, disabled), ai_model, policy)
    extra["provenanceDiff"] = provenance.differences(extra["provenance"], previous_extra.get("provenance"))

    snapshots.save(root, sources)                # 留給下一次檢測比對用;存在這套工具自己的資料夾,不寫進專案
    scan_id = store.save_scan(
        root, mode=mode, files=files, findings=findings, health=health,
        readonly_changed=changed, usage=usage, graph=cytoscape,
        diff_summary=diff.summary() if diff else None, fixed=diff.fixed if diff else [],
        started_at=started, extra=extra,
    )
    store.audit("scan", root, scan=scan_id, mode=mode, files=len(files), findings=len(findings), health=health,
                gate=gate["result"], gatePolicy=gate["policyText"], selfCheck=self_check["ok"],
                app=extra["provenance"]["app"])
    _audit_egress(store, root, scan_id, ai_egress)
    _share_merged_marks(store, root, findings, mark_details)
    conclude(f"已存成第 {scan_id} 次檢測,共 {len(findings)} 個問題。")
    return ScanResult(scan_id, findings, health, diff, changed, usage, len(files), loc, cycles, gate, extra)
