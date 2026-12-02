"""Run Argus on its own source code (Quick scan: no AI, no network, nothing executed) and fail on open security issues.

用法(專案根目錄):python scripts/self_scan.py [--out 資料夾]
- 用全新的暫存資料夾當 CODEREVIEW_HOME,不碰使用者的資料;報告(HTML、JSON、SARIF)寫到 --out(預設暫存資料夾)。
- tests/ 與 docs/ 不算:測試用的範例專案故意寫了有漏洞的程式。
- 還沒處理的資安問題(嚴重、高)或寫在程式裡的金鑰,結束碼是 1;CI 用它擋下合併。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = ("tests/", "docs/")
BLOCKING = ("critical", "high")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="", help="folder for the HTML, JSON and SARIF reports")
    args = parser.parse_args()
    home = Path(tempfile.mkdtemp(prefix="argus-selfscan-"))
    out = Path(args.out).resolve() if args.out else home / "reports"
    out.mkdir(parents=True, exist_ok=True)
    db = home / "codereview.db"
    env = {**os.environ, "CODEREVIEW_HOME": str(home), "CODEREVIEW_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"}
    command = [sys.executable, "-m", "codereview.cli", "scan", str(ROOT), "--mode", "quick", "--provider", "none",
               "--db", str(db), "--lang", "en", "--out", str(out / "argus-self.html"), "--json", str(out / "argus-self.json"),
               "--sarif", str(out / "argus-self.sarif")]
    done = subprocess.run(command, cwd=ROOT, env=env, check=False)
    if done.returncode not in (0, 2):                              # 2 是品質門檻沒過;這裡自己判斷,不靠門檻
        print(f"Self-scan did not finish (exit code {done.returncode}).")
        return 1
    sys.path.insert(0, str(ROOT / "src"))
    from codereview.storage.db import Store

    store = Store(f"sqlite:///{db.as_posix()}")
    scan_id = store.latest_scan_id(str(ROOT))
    rows = [d for d in store.current_findings(scan_id)
            if not d["file_path"].replace("\\", "/").startswith(SKIP) and d.get("verified", True)]
    blocking = [d for d in rows if (d["category"] == "security" and d["severity"] in BLOCKING) or d.get("source") == "secrets"]
    summary = {"open": len(rows), "blocking": len(blocking),
               "by_severity": {s: sum(1 for d in rows if d["severity"] == s) for s in ("critical", "high", "medium", "low")}}
    print(json.dumps(summary, indent=1))
    for d in blocking[:30]:
        print(f'BLOCKING {d["severity"]} {d["rule_id"]} {d["file_path"]}:{d["line_start"]} {d["title"]}')
    print(f"Reports: {out}")
    return 1 if blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
