"""第 6 代:後端的每一個畫面屬性,在真的檢測結果上都讀得出來(不丟例外、型別對)。

畫面上看得到的東西都是從這些屬性來的;一個屬性在某種資料下算錯(例如空的清單、少了欄位),
畫面就會整塊空白或出錯。這裡在一個真的檢測過的小專案上,每一頁都切過去,把所有屬性讀一遍。
"""
from __future__ import annotations

import pytest

APP = '''import os
import sqlite3
import subprocess


def run(cmd):
    return subprocess.call(cmd, shell=True)


def load(name):
    return eval(name)


def find(db, name):
    return db.execute("SELECT * FROM users WHERE name = '" + name + "'")


class Store:
    def __init__(self):
        self.conn = sqlite3.connect("x.db")

    def total(self, items):
        return sum(items)
'''


@pytest.fixture
def scanned(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import PAGES, Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text(APP, encoding="utf-8")
    (root / "test_app.py").write_text("from app import load\n\n\ndef test_load():\n    assert load('1') == 1\n",
                                      encoding="utf-8")
    options = ScanOptions(behaviour=False, run_tests=False)
    run_scan(root, store, "quick", options=options)
    (root / "app.py").write_text(APP.replace("return sum(items)", "return sum(items) + 1"), encoding="utf-8")
    run_scan(root, store, "quick", options=options)
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, PAGES


def _properties(backend) -> list[str]:
    meta = backend.metaObject()
    return [meta.property(i).name() for i in range(meta.propertyCount()) if meta.property(i).name() != "objectName"]


def _read(backend, name: str):
    """直接叫 Python 的 getter:經過 backend.property() 的話,getter 丟出的例外會被 PySide 印出來吞掉、回傳 0,測試抓不到。"""
    for cls in type(backend).__mro__:
        getter = getattr(cls.__dict__.get(name), "fget", None)
        if getter is not None:
            return getter(backend)
    return backend.property(name)


def test_every_view_property_reads_on_every_page(scanned):
    backend, pages = scanned
    names = _properties(backend)
    assert len(names) > 150
    failures = []
    for page in pages:
        backend.setPage(page)
        for name in names:
            try:
                _read(backend, name)
            except Exception as exc:  # noqa: BLE001 - 收集起來一次報
                failures.append(f"{page}/{name}: {type(exc).__name__}: {exc}")
    assert not failures, failures[:10]


def test_view_properties_in_english_and_without_a_project(scanned, store):
    from codereview.desktop.backend import Backend

    backend, _pages = scanned
    backend.setLanguage("en")
    failures = []
    for target in (backend, Backend(store)):                 # 英文介面;以及沒有打開專案的
        for name in _properties(target):
            try:
                _read(target, name)
            except Exception as exc:  # noqa: BLE001 - 收集起來一次報
                failures.append(f"{name}: {type(exc).__name__}: {exc}")
    assert not failures, failures[:10]
    assert backend.property("language") == "en"
