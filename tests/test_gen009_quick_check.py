"""第 9 代第 3 輪:改完程式的快速檢查會挑對要跑的測試。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _module():
    spec = importlib.util.spec_from_file_location("quick_check", ROOT / "scripts" / "evolve" / "quick_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_quick_check_steps_include_the_guards():
    module = _module()
    names = [name for name, _cmd in module.steps()]
    assert names == ["程式碼檢查", "複雜度與介面載入", "文字的翻譯", "這次改過的測試與用到改過的程式的測試"]
    guards = module.steps()[1][1]
    assert any("test_qml_loads_and_every_page_renders_without_warnings" in part for part in guards)
    assert all(Path(ROOT / p).is_file() for p in module._i18n_tests())
    assert all(p.startswith("tests/") and p.endswith(".py") for p in module._changed_tests())
