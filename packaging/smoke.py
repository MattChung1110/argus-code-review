"""打包版的冒煙測試:用打包好的程式跑 --argus-smoke,確認它能檢測、介面能開(細節見 src/codereview/desktop/smoke.py)。

用法(在專案根目錄):python packaging/smoke.py [版次]
只跑 dist/build<版次>/ 裡打包好的程式(Windows:Argus/Argus.exe;Linux:Argus/Argus;macOS:Argus.app),
不接受任意路徑:這個腳本會執行它;沒給版次時用最新的那一份。全部正常時結束碼是 0;build.py 打包完會自動跑。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _program(folder: Path) -> Path:
    if sys.platform == "win32":
        return folder / "Argus" / "Argus.exe"
    if sys.platform == "darwin":
        return folder / "Argus.app" / "Contents" / "MacOS" / "Argus"
    return folder / "Argus" / "Argus"


def build_exe(build: int) -> Path:
    """dist 底下某個版次打包好的程式。"""
    return _program(ROOT / "dist" / f"build{int(build)}")


def latest_exe() -> Path | None:
    builds = []
    for folder in (ROOT / "dist").glob("build*"):
        match = re.fullmatch(r"build(\d+)", folder.name)
        exe = _program(folder)
        if match and exe.is_file():
            builds.append((int(match.group(1)), exe))
    return max(builds)[1] if builds else None


def smoke_env(rhi_backend: str | None = None, platform_name: str | None = None) -> dict:
    """冒煙測試的環境。Windows 用看不見的 offscreen 視窗(只有軟體繪圖:3D 視圖由 smoke.py 另開看不見的一般視窗畫);
    Linux 的 offscreen 沒有 OpenGL,有螢幕(或 CI 的 xvfb)時用它,沒有才用 offscreen;macOS 用一般的視窗。
    rhi_backend:指定 Qt 的繪圖方式(例如 macOS 的 CI 主機沒有 Metal 時用 opengl)。"""
    name = platform_name or sys.platform
    env = dict(os.environ)
    if name == "win32" or (name.startswith("linux") and not env.get("DISPLAY") and not env.get("WAYLAND_DISPLAY")):
        env["QT_QPA_PLATFORM"] = "offscreen"
    if rhi_backend:
        env["QSG_RHI_BACKEND"] = rhi_backend
    return env


def smoke(exe: Path, timeout: int = 600, rhi_backend: str | None = None) -> dict:
    """跑一次冒煙測試,回傳報告(多一個 exitCode)。不碰使用者的資料。"""
    with tempfile.TemporaryDirectory(prefix="argus-smoke-run-") as folder:
        report_path = Path(folder) / "report.json"
        env = smoke_env(rhi_backend)
        try:
            done = subprocess.run([str(exe), "--argus-smoke", str(report_path)], env=env, timeout=timeout,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        except subprocess.TimeoutExpired as exc:              # 卡住:照樣回報告,main 才印得出失敗摘要
            return {"ok": False, "error": f"超過 {timeout} 秒沒有結束", "stderr": str(exc.stderr or "")[-2000:],
                    "exitCode": None}
        report = None
        if report_path.is_file():
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
            except ValueError:                                # 寫到一半就當掉:報告不是完整的 JSON
                report = None
        if not isinstance(report, dict):
            report = {"ok": False, "error": "沒有產生完整的報告", "stderr": done.stderr[-2000:]}
        report["exitCode"] = done.returncode
        return report


def main() -> int:
    if len(sys.argv) > 1:
        if not sys.argv[1].isdigit():
            print("版次要是數字,例如:python packaging/smoke.py 20")
            return 2
        exe = build_exe(int(sys.argv[1]))
    else:
        exe = latest_exe()
    if exe is None or not exe.is_file():
        print("找不到打包好的程式:先跑 python packaging/build.py,或給已經打包過的版次。")
        return 2
    report = smoke(exe)
    print(f"{exe}")
    for step in report.get("steps", []):
        print(" ", step)
    for name, passed in (report.get("checks") or {}).items():
        print(f"  {'通過' if passed else '失敗'} {name}")
    if report.get("warnings"):
        print("  QML 警告:", *report["warnings"][:5], sep="\n    ")
    if report.get("error"):
        print("  錯誤:", report["error"])
    print("冒煙測試" + ("通過" if report.get("ok") and report["exitCode"] == 0 else "失敗") + f"({report.get('seconds', '?')} 秒)")
    return 0 if report.get("ok") and report["exitCode"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
