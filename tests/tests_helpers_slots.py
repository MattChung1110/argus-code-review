"""每一個動作都按一次的測試共用的部分:要按哪些、參數怎麼給(第 11、12 代)。"""
from __future__ import annotations

import inspect
import re

SKIP = {
    "startScan", "startVerifyScan", "runSeededTest", "runBenchmark", "startLiveUi", "runTrial", "runTrialCase",
    "runAllTrials", "refreshTools", "runCleanup",
    "testAiConnection", "testOllama", "checkUpdate", "askQuestion", "suggestFix", "suggestModulesWithAi",
    "reviewFixReportWithAi",
    "saveApiKey", "clearApiKey", "restoreData", "openInEditor",
}


def slots(extra_skip=()) -> list[str]:
    from codereview.desktop.backend import Backend

    skip = SKIP | set(extra_skip)
    return sorted(name for name, value in Backend.__dict__.items()
                  if callable(value) and hasattr(value, "_slots") and name not in skip)


def arguments(function, backend, root) -> list:
    fingerprint = backend._rows[0]["fingerprint"] if backend._rows else ""
    out = []
    for name, param in list(inspect.signature(function).parameters.items())[1:]:
        if param.default is not inspect.Parameter.empty:
            break
        kind = param.annotation if isinstance(param.annotation, str) else getattr(param.annotation, "__name__", "")
        lowered = name.lower()
        inner = re.sub(r"(?i)^\s*optional\[(.*)\]\s*$", r"\1", kind).split("|", 1)[0]   # Optional[int]、int | None 看 int
        base = inner.split("[", 1)[0].strip().lower()          # list[int] 看的是 list;Point 這類名字裡有 int 的不算 int
        if base == "int":
            out.append(0)
        elif base == "bool":
            out.append(False)
        elif base == "float":
            out.append(0.0)
        elif base in ("list", "sequence"):
            out.append([])
        elif "fingerprint" in lowered:
            out.append(fingerprint)
        elif lowered in ("path", "root", "root_path", "folder"):
            out.append(str(root))
        else:
            out.append("")
    return out
