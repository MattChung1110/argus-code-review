"""專案設定(專案設定頁存的)換成檢測選項:畫面與命令列用同一份,CI 的結果才會和畫面一樣。

專案設定:排除的路徑、不送 AI 的路徑、停用的規則(含理由)、自訂規則、品質門檻、專案測試的指令與 Python、行為基準。
「要不要執行專案自己的測試」不從這裡決定:畫面要先問過是否信任,命令列要明寫 --run-tests。
"""
from __future__ import annotations


def project_fields(store, root) -> dict:
    """這個專案存下的設定裡,和檢測選項有關的欄位(沒有設定時是空的或預設值)。"""
    from codereview import project_file

    project = store.project_settings(root)
    shared = project_file.load(root)                    # 第 24 代:專案資料夾裡的 .argus.toml(團隊共用)
    disabled = list(project.get("disabled_rules") or [])
    known = {d.get("rule") for d in disabled if isinstance(d, dict)}
    disabled += [d for d in shared["disable"] if d["rule"] not in known]
    return {
        # 存成 null 的設定(畫面清空、手動編輯)當成沒有設定:不能變成字串 "None",也不能讓 tuple(None) 丟例外
        # 第 38 代:.argus.toml 的 include(預設不檢測、要加回來的資料夾)用「!路徑」放在同一份清單,
        # 每個拿 excludes 走訪專案的地方(檢測、預覽、只檢查異動)都會照著加回來(discovery.Scope)
        "excludes": tuple(dict.fromkeys([*(project.get("excludes") or []), *shared["exclude"],
                                         *(f"!{item}" for item in shared.get("include", []))])),
        "ai_excludes": tuple(dict.fromkeys([*(project.get("ai_excludes") or []), *shared["ai_exclude"]])),
        "disabled_rules": tuple(disabled),
        "severity_overrides": tuple(sorted(shared["severity"].items())),
        "config_notes": tuple(shared["problems"]),
        "custom_rules": tuple(project.get("custom_rules") or []),
        "gate_policy": dict(project.get("gate_policy") or {}),
        "test_command": str(project.get("test_command") or ""),
        "test_python": str(project.get("test_python") or ""),
        "noise_filter": bool(True if project.get("noise_filter") is None else project.get("noise_filter")),
        "noise_disabled": tuple(project.get("noise_disabled") or []),
    }


def behaviour_on(store, root, mode: str) -> bool:
    """行為基準要不要比對:快速檢測不比對;其他照專案設定(預設要)。"""
    value = store.project_settings(root).get("behaviour")
    return mode != "quick" and bool(True if value is None else value)     # 存成 null 的:當成沒有設定(預設要)


def wants_tests(store, root) -> bool:
    """專案設定有沒有打開「執行專案自己的測試」。"""
    return bool(store.project_settings(root).get("run_tests", False))
