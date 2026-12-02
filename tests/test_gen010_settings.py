"""第 10 代第 7 輪:補測試(設定頁與專案清單:儲存設定記進稽核、金鑰格式不對不存、新增與移除專案)。

金鑰只測格式不對的情況:格式對的會真的存進系統的金鑰保管處,不在測試裡做。
"""
from __future__ import annotations


def _backend(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    return Backend(store)


def test_save_settings_audits_only_changes(store):
    backend = _backend(store)
    backend.saveSettings("ollama", "", "qwen2.5-coder", "http://127.0.0.1:11434", "3", False)
    assert backend._settings.values["provider"] == "ollama" and backend._settings.values["adversarial"] == "0"
    events = [e for e in store.audit_rows() if e["action"] == "settings"]
    assert "設定已儲存" in backend._notice and events and "provider" in str(events[0])
    backend.saveSettings("ollama", "", "qwen2.5-coder", "http://127.0.0.1:11434", "3", False)
    assert len([e for e in store.audit_rows() if e["action"] == "settings"]) == len(events)      # 沒有改:不記


def test_bad_api_keys_are_not_saved(store, monkeypatch):
    from codereview.desktop import backend as module

    saved = []
    monkeypatch.setattr(module.keystore, "save", lambda key: saved.append(key))
    backend = _backend(store)
    for bad in ("", "abc", "sk-ant-short", "sk-ant-has space inside-1234567890"):
        assert backend.saveApiKey(bad) is False
    assert not saved and "看起來不是 Claude 的 API 金鑰" in backend._notice


def test_add_open_and_remove_projects(store, tmp_path):
    backend = _backend(store)
    backend.addProjectPath(str(tmp_path / "missing"))
    assert "找不到資料夾" in backend._notice and not store.list_projects()
    root = tmp_path / "proj"
    root.mkdir()
    backend.addProjectPath(str(root))
    backend.addProjectPath(str(root))                                    # 再選一次只是打開
    projects = store.list_projects()
    assert len(projects) == 1 and backend._project_path == str(root.resolve())
    assert [r["name"] for r in backend._project_rows()] == ["proj"] and backend._project_rows()[0]["current"]
    backend.removeProject(projects[0]["root_path"])
    assert not store.list_projects() and root.is_dir()                   # 專案資料夾不動
