"""命令列:codereview scan <路徑> / codereview ask <路徑> <問題> / codereview gui。

給 CI 用:`codereview scan . --mode quick --gate --json result.json`,品質門檻失敗時結束碼是 2。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from codereview import cli_text
from codereview.ai import extras
from codereview.ai.providers import make_provider
from codereview.desktop.insights import layout_graph
from codereview.reports import exports
from codereview.reports.html import build_report_context, render_report
from codereview.scan import AI_MODES, MODES, ScanOptions, run_scan
from codereview.storage.db import Store, data_dir

GATE_FAILED = 2


def _store(db: str | None, db_url: str | None = None) -> Store:
    """資料庫位置的優先順序:--db-url、--db、環境變數 CODEREVIEW_DB_URL、使用者資料夾裡的 SQLite。"""
    url = db_url or (f"sqlite:///{Path(db).resolve().as_posix()}" if db else os.environ.get("CODEREVIEW_DB_URL"))
    return Store(url or None)


def _outside(parser: argparse.ArgumentParser, root: Path, target: str | None) -> Path | None:
    if target is None:
        return None
    path = Path(target).resolve()
    if path.is_relative_to(root):
        parser.error("輸出檔不能寫在被檢測的專案資料夾內(本工具不修改專案內容)")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def main(argv: list[str] | None = None) -> int:
    # 輸出被導到檔案或管線(CI、其他程式讀)時一律用 UTF-8;Windows 預設是 cp950,別的系統讀到會是亂碼
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            try:
                stream.reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command in ("scan", "seedtest") and not Path(args.path).is_dir():
        print(f"找不到要檢測的資料夾:{args.path}", file=sys.stderr)
        return 1
    if args.command == "gui" and not args.db and not args.db_url and not os.environ.get("CODEREVIEW_DB_URL"):
        from codereview.desktop.app import run

        return run()                # 預設的資料庫:讓 run 先換上等待還原的備份,再打開資料庫
    store = _store(args.db, args.db_url)
    from codereview.storage.migrate import upgrade

    upgrade(store)

    if args.command == "gui":
        from codereview.desktop.app import run

        return run(store)
    commands ={"benchmark": _benchmark, "seedtest": _seedtest, "audit": _audit}
    if args.command in commands:
        return commands[args.command](args, store)
    if args.command == "ask":
        return _ask(parser, args, store, Path(args.path).resolve())
    return _scan(parser, args, store)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="codereview", description="程式碼檢測工具(只讀取,不修改原始碼)")
    sub = parser.add_subparsers(dest="command", required=True)

    def database_options(command: argparse.ArgumentParser) -> None:
        command.add_argument("--db", help="SQLite 資料庫檔案路徑(預設在使用者資料夾)")
        command.add_argument("--db-url", help="資料庫連線字串,例如團隊共用的 PostgreSQL")

    def ai_options(command: argparse.ArgumentParser) -> None:
        command.add_argument("--provider", choices=["claude", "ollama", "none"], default="claude")
        command.add_argument("--model", help="AI 模型名稱(預設 claude-opus-5-5)")

    scan = sub.add_parser("scan", help="檢測一個專案資料夾")
    scan.add_argument("path")
    scan.add_argument("--mode", choices=MODES, default="standard",
                      help="quick 只讀檔案;dynamic 加上實際執行(行為基準);standard 加上 AI 審查;deep 加上跨檔案與反方審查;"
                           "full 再加 AI 設計模擬資料與權限檢查")
    ai_options(scan)
    database_options(scan)
    scan.add_argument("--cost-cap", type=float, default=0.0, help="AI 費用上限(美元),0 表示不限")
    scan.add_argument("--ai-parallel", type=int, default=1, metavar="N",
                      help="AI 審查同時送出幾個檔案(預設 1,一個一個送)。結果相同,只是比較快;到達費用上限時,已經送出的那幾個仍然會算錢")
    scan.add_argument("--out", help="HTML 報告輸出路徑")
    scan.add_argument("--json", help="另外輸出 JSON 結果(給 CI 或其他工具)")
    scan.add_argument("--xlsx", help="另外輸出 Excel 問題清單")
    scan.add_argument("--sbom", help="另外輸出軟體物料清單(CycloneDX 1.6 JSON):專案宣告用了哪些套件")
    scan.add_argument("--sarif", help="另外輸出 SARIF(GitHub、Azure DevOps、GitLab 的程式碼掃描頁面讀這個格式)")
    scan.add_argument("--pdf", help="另外輸出 PDF 摘要")
    scan.add_argument("--no-project-settings", action="store_true",
                      help="不套用專案設定(排除的路徑、停用的規則、自訂規則、門檻……);預設會套用,和畫面的結果一樣")
    scan.add_argument("--changed", action="store_true",
                      help="只檢查異動:和上一次檢測比改過、新增的檔案,加上匯入了它們的檔案;其他沿用上一次的結果"
                           "(適合放在 pre-commit 或 CI)。還沒檢測過時檢查整個專案")
    scan.add_argument("--since", metavar="分支",
                      help="只檢查這個分支(含還沒提交的修改)相對指定分支改了的檔案,例如 --since origin/main;"
                           "寫 auto 會依序找 origin/main、origin/master、main、master(適合放在 PR 的 CI)")
    scan.add_argument("--markdown", help="另外輸出 Markdown 摘要(貼到 PR、聊天室;CI 可以寫到 $GITHUB_STEP_SUMMARY)")
    scan.add_argument("--lang", choices=["zh_TW", "zh_CN", "en"], default="zh_TW",
                      help="HTML 報告、Markdown 摘要、Excel、JSON、SARIF、終端輸出與 AI 寫問題用的語言(預設繁體中文);"
                           "JSON 與 SARIF 的鍵、規則代號不變")
    scan.add_argument("--history-secrets", action="store_true",
                      help="另外找 git 歷史裡已經刪掉、但還查得到的金鑰(最近 500 個提交;唯讀)")
    scan.add_argument("--behaviour", action="store_true",
                      help="建立並比對行為基準:在副本上用固定的模擬資料執行每個函式,結果和以前不同就報")
    scan.add_argument("--test-command", default="", help="自訂的測試指令(例如 \"npm test\");搭配 --run-tests")
    scan.add_argument("--test-python", default="", help="用哪個 Python 跑 pytest(專案自己的虛擬環境)")
    scan.add_argument("--run-tests", action="store_true", help="把專案複製一份,在副本上執行它自己的測試(pytest)")
    scan.add_argument("--baseline", metavar="檔案",
                      help="只看基準檔之外新出現的問題;和 --gate 一起用時,只有新的嚴重、高風險問題才擋(舊專案導入用)")
    scan.add_argument("--write-baseline", metavar="檔案",
                      help="把這次還沒處理的問題記成基準檔(不能放在被檢測的專案裡;之後自己複製進去提交)")
    scan.add_argument("--only-changed-lines", action="store_true",
                      help="和 --since 一起用:只列出、只擋落在這個分支改到的行上的問題(舊的程式裡原本的問題不算)")
    scan.add_argument("--gate", action="store_true", help=f"品質門檻失敗時以結束碼 {GATE_FAILED} 結束")

    ask = sub.add_parser("ask", help="針對最近一次檢測的結果向 AI 提問")
    ask.add_argument("path")
    ask.add_argument("question")
    ai_options(ask)
    database_options(ask)

    bench = sub.add_parser("benchmark", help="用內建的題庫量這套工具的準確度(精確率與召回率)")
    bench.add_argument("--json", help="把完整結果另外存成 JSON")
    database_options(bench)

    seed = sub.add_parser("seedtest", help="在專案的副本裡植入已知的 bug,看檢測抓到幾個(不會更動專案)")
    seed.add_argument("path")
    seed.add_argument("--json", help="把完整結果另外存成 JSON")
    seed.add_argument("--mode", choices=MODES, default="quick", help="quick 不用 AI;standard 與 deep 會把副本送給 AI(要費用)")
    seed.add_argument("--seed", type=int, default=0, help="亂數種子:同一個種子每次抽到同樣的位置")
    seed.add_argument("--per-operator", type=int, default=3, help="每一種改法最多植入幾個")
    seed.add_argument("--require", type=float, default=0.0,
                      help="當掉類與資安類的抓到比例低於這個值(0 到 1)時,以結束碼 2 結束")
    ai_options(seed)
    database_options(seed)

    audit = sub.add_parser("audit", help="檢查稽核紀錄有沒有被改過,或匯出稽核紀錄")
    audit.add_argument("--export", help="把稽核紀錄匯出成 CSV")
    database_options(audit)

    gui = sub.add_parser("gui", help="開啟桌面介面")
    database_options(gui)

    return parser


def _benchmark(args, store: Store) -> int:
    from codereview.trust import benchmark

    outcome = benchmark.run()
    benchmark.save(outcome)
    store.audit("benchmark", "內建題庫", recall=outcome["overall"]["recall"], precision=outcome["overall"]["precision"])
    if args.json:
        Path(args.json).write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding="utf-8")
    print(benchmark.summary_text(outcome))
    return 0


def _seedtest(args, store: Store) -> int:
    from codereview.trust import seeded

    seed_provider = None if args.mode not in AI_MODES or args.provider == "none" else make_provider(args.provider, args.model)
    outcome = seeded.run(Path(args.path).resolve(), mode=args.mode, provider=seed_provider, seed=args.seed,
                         per_operator=args.per_operator,
                         progress=lambda step: print(f"[進行中] {step}"))
    seeded.save(outcome)
    store.audit("seedtest", str(Path(args.path).resolve()),
                **{k: outcome["total"][k] for k in ("planted", "caught", "weak", "missed")})
    if args.json:
        Path(args.json).write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding="utf-8")
    print(seeded.summary_text(outcome))
    solid = [k for k in outcome["kinds"] if k["kind"] in ("crash", "security")]     # 直接的寫法才當門檻
    planted = sum(k["planted"] for k in solid)
    rate = sum(k["caught"] for k in solid) / planted if planted else 1.0
    return GATE_FAILED if rate < args.require else 0


def _audit(args, store: Store) -> int:
    check = store.verify_audit()
    print(f"稽核紀錄:{check['count']} 筆," + ("沒有被改過。" if check["ok"] else f"第 {check['brokenAt']} 筆之後對不上,紀錄被改過或刪過。"))
    if args.export:
        exports.write_audit_csv(store, Path(args.export))
        print(f"已匯出:{args.export}")
    return 0 if check["ok"] else 1


def _ask(parser: argparse.ArgumentParser, args, store: Store, root: Path) -> int:
    scan_id = store.latest_scan_id(root)
    if scan_id is None:
        parser.error("這個資料夾還沒有檢測紀錄,請先執行 codereview scan")
    if args.provider == "none":
        parser.error("提問需要 AI,請指定 --provider claude 或 ollama")
    info, rows = store.scan_info(scan_id), store.findings_of(scan_id)
    layout = layout_graph(info["graph"], store.files_of(scan_id), rows)
    context = extras.build_qa_context(rows, layout["nodes"], info["extra"].get("schema", {}).get("tables", []))
    answer, _usage = extras.answer_question(make_provider(args.provider, args.model), args.question, context)
    print(answer["answer"])
    for reference in answer["references"]:
        print(f"  {reference['file']}:{reference['line']}  {reference['note']}")
    return 0


def _scan_options(args, root: Path, store: Store) -> ScanOptions:
    """命令列的檢測選項:先套用專案設定(和畫面一樣),命令列明寫的參數優先。
    專案自己的測試只有寫了 --run-tests 才執行(命令列沒有「是否信任這個專案」的詢問)。"""
    from codereview import project_options

    fields = {} if args.no_project_settings else project_options.project_fields(store, root)
    if args.test_command:
        fields["test_command"] = args.test_command
    if args.test_python:
        fields["test_python"] = args.test_python
    behaviour = args.behaviour or (args.mode != "quick" and (args.no_project_settings
                                                              or project_options.behaviour_on(store, root, args.mode)))
    return ScanOptions(cost_cap_usd=args.cost_cap, ai_parallel=max(1, args.ai_parallel), run_tests=args.run_tests,
                       history_secrets=bool(getattr(args, "history_secrets", False)),
                       behaviour=behaviour, ai_language=args.lang, **fields)


def _branch_only(root: Path, options: ScanOptions, base: str, language: str = "zh_TW") -> ScanOptions | None:
    """--since:範圍縮成這個分支相對 base 改了的程式檔(第 18 代)。找不到分支時檢查整個專案並說明;
    什麼都沒改時不檢測(回傳 None,結束碼 0)。"""
    from dataclasses import replace

    from codereview import gitinfo
    from codereview.discovery import discover

    info = gitinfo.branch_changes(root, base)
    if info["error"]:
        print(cli_text.line(language, "[範圍] {}這次檢查整個專案。", cli_text.message(language, info["error"])))
        return options
    known = {f.path for f in discover(root, options.excludes)}
    paths = [p for p in info["paths"] if p in known]
    if not paths:
        print(cli_text.line(language, "[範圍] 和 {} 比,沒有改過或新加的程式檔,不用檢測。", info["base"]))
        return None
    print(cli_text.line(language, "[範圍] 這個分支相對 {}(分岔點 {})改了 {} 個程式檔,只檢查這些。",
                        info["base"], info["mergeBase"], len(paths)))
    return replace(options, scope_paths=tuple(paths), keep_related=True, scope_label=f"這個分支改了的(相對 {info['base']})")


def _changed_only(root: Path, store: Store, options: ScanOptions, language: str = "zh_TW") -> ScanOptions | None:
    """--changed:範圍縮成和上一次檢測比異動的檔案(加上匯入了它們的)。還沒檢測過時檢查整個專案;
    什麼都沒改時不檢測(回傳 None,結束碼 0,pre-commit 不會擋)。"""
    from dataclasses import replace

    from codereview.changes import changed_scope

    scope = changed_scope(root, store, options.excludes)
    if scope is None:
        print(cli_text.line(language, "[範圍] 這個專案還沒檢測過,這次檢查整個專案;之後就能只檢查異動。"))
        return options
    if not scope["paths"]:
        print(cli_text.line(language, "[範圍] 和上一次檢測比,沒有改過或新加的程式檔,不用檢測。"))
        return None
    print(cli_text.line(language, "[範圍] 只檢查異動:改過 {} 個、新增 {} 個、刪除 {} 個,加上匯入了它們的 {} 個,共檢查 {} 個檔案。",
                        len(scope["changed"]), len(scope["added"]), len(scope["deleted"]), len(scope["related"]),
                        len(scope["paths"])))
    return replace(options, scope_paths=tuple(scope["paths"]), keep_related=True, scope_label="只檢查異動")


def _scan(parser: argparse.ArgumentParser, args, store: Store) -> int:
    root = Path(args.path).resolve()
    out = _outside(parser, root, args.out)
    json_out, xlsx_out, pdf_out = (_outside(parser, root, t) for t in (args.json, args.xlsx, args.pdf))
    # --sbom 與 --sarif 也在檢測之前檢查:路徑不對就馬上說,不要等整個檢測跑完才失敗
    sbom_out, sarif_out = (_outside(parser, root, t) for t in (args.sbom, args.sarif))
    markdown_out = _outside(parser, root, args.markdown)
    baseline_out = _outside(parser, root, getattr(args, "write_baseline", None))
    known = _read_baseline(parser, getattr(args, "baseline", None))
    options = _scan_options(args, root, store)
    if args.changed:
        options = _changed_only(root, store, options, args.lang)
        if options is None:
            return 0
    if getattr(args, "since", None):
        options = _branch_only(root, options, args.since, args.lang)
        if options is None:
            return 0
    provider = make_provider(args.provider, args.model) if args.mode in AI_MODES else None
    result = run_scan(root, store, mode=args.mode, provider=provider,
                      progress=lambda stage: print(cli_text.line(args.lang, "[進行中] {}", cli_text.stage(args.lang, stage))),
                      options=options)
    out = _write_outputs(store, result.scan_id, root, out, json_out, xlsx_out, sbom_out, sarif_out, pdf_out,
                         language=args.lang)
    if markdown_out:
        from codereview.reports.summary_md import markdown_summary

        text = markdown_summary(store.scan_info(result.scan_id), store.current_findings(result.scan_id), args.lang)
        # 附加在後面:CI 的工作摘要檔($GITHUB_STEP_SUMMARY)可能已經有別的步驟寫的內容
        with markdown_out.open("a", encoding="utf-8") as handle:
            handle.write(text)
    _print_result(result, out, args.lang)
    current = store.current_findings(result.scan_id)
    if baseline_out:
        from codereview import baseline

        print(cli_text.line(args.lang, "[基準] 記下 {} 個還沒處理的問題:{}", baseline.write(baseline_out, current), baseline_out))
    if getattr(args, "only_changed_lines", False):
        current = _changed_line_findings(root, args, current)
        if known is None:
            return _changed_lines_gate(args, current)
    if known is not None:
        return _baseline_gate(args, current, known)
    return GATE_FAILED if args.gate and result.gate["result"] == "fail" else 0


def _read_baseline(parser: argparse.ArgumentParser, path: str | None) -> set[str] | None:
    """--baseline 的檔案;讀不到或格式不對時直接結束並說明(不要等檢測跑完才失敗)。"""
    if not path:
        return None
    from codereview import baseline

    try:
        return baseline.load(path)
    except ValueError as exc:
        parser.error(str(exc))
    return None


def _changed_line_findings(root: Path, args, current: list[dict]) -> list[dict]:
    """--only-changed-lines:只留下落在這個分支改到的行上的問題。"""
    from codereview import gitinfo

    changed = gitinfo.changed_lines(root, getattr(args, "since", None) or "auto")
    if changed["error"]:
        print(cli_text.line(args.lang, "[改到的行] {}這次照全部的問題算。", cli_text.message(args.lang, changed["error"])))
        return current
    kept = gitinfo.on_changed_lines(current, changed)
    print(cli_text.line(args.lang, "[改到的行] 相對 {} 改到 {} 行、新增 {} 個檔案;落在改到的行上的問題 {} 個(全部 {} 個)。",
                        changed["base"], sum(len(v) for v in changed["lines"].values()), len(changed["new"]), len(kept),
                        len(current)))
    return kept


def _title(args, title: str) -> str:
    """終端列出的問題標題跟著 --lang(和 HTML 報告同一套翻譯)。"""
    from codereview.reports.export_labels import Localizer

    return Localizer(getattr(args, "lang", "zh_TW")).title(title)


def _changed_lines_gate(args, current: list[dict]) -> int:
    from codereview import baseline

    blocking = baseline.blocking([f for f in current if not f.get("mark") and f.get("verified", True)])
    for f in sorted(blocking, key=lambda d: (d["file_path"], d["line_start"]))[:20]:
        print(f"  - {f['severity']}  {f['file_path']}:{f['line_start']}  {_title(args, f['title'])}")
    return GATE_FAILED if args.gate and blocking else 0


def _baseline_gate(args, current: list[dict], known: set[str]) -> int:
    """有基準檔時:列出基準之外新出現的問題;--gate 時只有新的嚴重、高風險問題才擋。"""
    from codereview import baseline

    new = baseline.new_findings(current, known)
    blocking = baseline.blocking(new)
    print(cli_text.line(args.lang, "[基準] 基準之外新出現 {} 個問題(其中嚴重、高風險 {} 個);基準裡原本的不算。",
                        len(new), len(blocking)))
    for f in sorted(blocking, key=lambda d: (d["file_path"], d["line_start"]))[:20]:
        print(f"  - {f['severity']}  {f['file_path']}:{f['line_start']}  {_title(args, f['title'])}")
    return GATE_FAILED if args.gate and blocking else 0


def _write_outputs(store: Store, scan_id: int, root: Path, out, json_out, xlsx_out, sbom_out, sarif_out, pdf_out,
                   language: str = "zh_TW") -> Path:
    """HTML 報告一定寫;其他格式有指定才寫。回傳 HTML 報告的位置。"""
    out = out or data_dir() / "reports" / f"scan_{scan_id}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_report(build_report_context(store, scan_id, language), language=language), encoding="utf-8")
    if json_out:
        exports.write_json(store, scan_id, json_out, language)
    if xlsx_out:
        exports.write_xlsx(store, scan_id, xlsx_out, language=language)
    if sbom_out:
        from codereview.reports import sbom

        sbom.write(root, sbom_out)
    if sarif_out:
        exports.write_sarif(store, scan_id, sarif_out, language)
    if pdf_out:
        from PySide6.QtGui import QGuiApplication

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
        exports.write_pdf(store, scan_id, pdf_out, language=language)
    return out


def _print_result(result, out: Path, language: str = "zh_TW") -> None:
    """結果摘要。language 不是繁體中文時,句型、門檻與原因換成那個語言(和 HTML 報告同一套翻譯);路徑照原樣。"""
    from codereview.reports.export_labels import Localizer

    local = Localizer(language)
    print(cli_text.line(language, "健康分數:{}", result.health))
    print(cli_text.line(language, "問題數:{}", len(result.findings)))
    print(cli_text.line(language, "品質門檻:{}({})", local.label(result.gate["label"]),
                        local.text(result.gate["reasons"][0]["text"])))
    if result.diff:
        s = result.diff.summary()
        print(cli_text.line(language, "與上次比較:新增 {}、還沒處理 {}、復發 {}、已修好 {}",
                            s["new"], s["persisting"], s["reappeared"], s["fixed"]))
    print(cli_text.line(language, "原始碼未被修改:{}", local.label("是" if not result.changed_files else "否")))
    if result.usage.input_tokens:
        print(cli_text.line(language, "AI 用量:約 US${}", f"{result.usage.cost_usd:.2f}"))
    print(cli_text.line(language, "報告:{}", out))


if __name__ == "__main__":
    raise SystemExit(main())
