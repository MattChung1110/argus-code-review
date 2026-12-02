"""資料一多就會卡住的寫法(SCL):用 Argus 自己真的出過的三種卡住的寫法當題目。"""
from __future__ import annotations

import textwrap

from codereview.analyzers import scale_checks


def _py(text: str):
    return {(f.rule_id, f.line_start) for f in scale_checks.python_findings("a.py", textwrap.dedent(text), "a")}


def _qml(text: str):
    return {f.rule_id for f in scale_checks.qml_findings("Page.qml", textwrap.dedent(text))}


def test_full_scan_of_the_same_rows_for_every_item_is_reported():
    found = _py('''
        def issues_of(function, findings):
            return [d for d in findings if d["path"] == function["path"]]


        def count(functions, rows):
            return sum(1 for f in functions if issues_of(f, rows))
    ''')
    assert ("SCL002", 7) in found


def test_grouping_first_is_not_reported():
    assert not _py('''
        def issues_of(function, by_file):
            return by_file.get(function["path"], [])


        def count(functions, rows):
            index = {}
            for d in rows:
                index.setdefault(d["path"], []).append(d)
            return sum(1 for f in functions if issues_of(f, index))
    ''')


def test_membership_in_a_list_inside_a_loop():
    found = _py('''
        def unique(items):
            out = []
            for x in items:
                if x not in out:
                    out.append(x)
            return out


        def fine(items):
            seen = set()
            for x in items:
                if x not in seen:
                    seen.add(x)
    ''')
    assert ("SCL001", 5) in found and not any(line > 9 for _rule, line in found)


def test_list_rebuilt_every_loop():
    assert ("SCL003", 5) in _py('''
        def build(items):
            out = []
            for x in items:
                out = out + [x]
            return out
    ''')


def test_qml_repeater_without_limit_and_full_size_canvas():
    assert _qml('''
        Item {
            Repeater {
                model: Backend.findings
                delegate: Text { text: modelData.title }
            }
            Repeater {
                model: Backend.findings.slice(0, 5)
                delegate: Text { text: modelData.title }
            }
        }
    ''') == {"SCL010"}
    assert _qml('''
        Flickable {
            id: view
            Item {
                id: sheet
                Canvas {
                    width: sheet.width
                    height: sheet.height
                    onPaint: {}
                }
            }
        }
    ''') == {"SCL011"}
    assert _qml('''
        Flickable {
            id: view
            Canvas {
                y: view.contentY
                height: view.height
                width: view.width
                onPaint: {}
            }
        }
    ''') == set()
