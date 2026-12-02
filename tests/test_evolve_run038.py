"""第 38 輪:每個可以點的地方都有名稱;每一句錯誤或空白的說明都講下一步。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_message_says_what_to_do_and_every_control_has_a_name():
    sys.path.insert(0, str(ROOT / "scripts" / "evolve"))
    import static_metrics

    ux = static_metrics.ux_metrics()
    assert ux["guidance_pct"] == 100.0, ux["unguided_examples"]
    assert ux["a11y_pct"] == 100.0
