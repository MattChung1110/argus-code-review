"""第 83 輪(覆蓋率):檢查新版本與 AI 測試連線的每一種回答。全部用假的連線與假的 anthropic 模組,不連網、不花錢。"""
from __future__ import annotations

import io
import json
import sys
from types import SimpleNamespace

from codereview.desktop import maintenance


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _online(monkeypatch, payload=None, error=None):
    from codereview.ai import providers

    monkeypatch.delenv("CODEREVIEW_OFFLINE", raising=False)

    def fake_open(url, timeout=8.0):
        if error:
            raise error
        return _Response(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(providers, "open_http", fake_open)


def test_update_check_answers_newer_latest_and_errors(monkeypatch):
    assert maintenance.check_update("  ", 20)["state"] == "error"                 # 測試是離線模式:空的網址讀 GitHub,也不連
    monkeypatch.setenv("CODEREVIEW_OFFLINE", "1")
    assert maintenance.check_update("https://example.invalid/latest.json", 20)["state"] == "error"
    _online(monkeypatch, {"version": "0.3.0", "build": 21, "url": "https://example.invalid/argus.zip", "notes": "新功能"})
    newer = maintenance.check_update("https://example.invalid/latest.json", 20)
    assert newer["state"] == "newer" and newer["build"] == 21 and "0.3.0" in newer["text"]
    assert maintenance.check_update("https://example.invalid/latest.json", 21)["state"] == "latest"
    _online(monkeypatch, error=OSError("連不上"))
    failed = maintenance.check_update("https://example.invalid/latest.json", 20)
    assert failed["state"] == "error" and "OSError" in failed["text"]


def test_ollama_connection_test(monkeypatch):
    from codereview.desktop import settings

    assert maintenance.test_ai("none", "", "")["ok"] is False
    assert "不認得" in maintenance.test_ai("other", "", "")["text"]
    monkeypatch.setattr(settings, "ollama_models", lambda host, timeout=4.0: None)
    assert "連不上 Ollama" in maintenance.test_ai("ollama", "qwen", "http://127.0.0.1:11434")["text"]
    monkeypatch.setattr(settings, "ollama_models", lambda host, timeout=4.0: ["llama3", "qwen2.5"])
    assert "沒有 gemma" in maintenance.test_ai("ollama", "gemma", "h")["text"]
    assert maintenance.test_ai("ollama", "qwen2.5", "h")["ok"] is True


def _fake_anthropic(monkeypatch, names=(), error=None):
    class _Models:
        def list(self, limit=20):
            if error:
                raise error
            return SimpleNamespace(data=[SimpleNamespace(id=n) for n in names])

    class Anthropic:
        def __init__(self, api_key=None):
            self.models = _Models()

    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=Anthropic))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only")
    monkeypatch.delenv("CODEREVIEW_OFFLINE", raising=False)


def test_claude_connection_test_only_lists_models(monkeypatch):
    monkeypatch.setenv("CODEREVIEW_OFFLINE", "1")
    assert "離線" in maintenance.test_ai("claude", "", "")["text"]
    _fake_anthropic(monkeypatch, names=["claude-opus-5-5", "claude-sonnet-5-5"])
    assert maintenance.test_ai("claude", "claude-opus-5-5", "")["ok"] is True
    assert "不在這個帳號" in maintenance.test_ai("claude", "claude-old", "")["text"]

    class AuthenticationError(Exception):
        pass

    class APIConnectionError(Exception):
        pass

    _fake_anthropic(monkeypatch, error=AuthenticationError())
    assert "金鑰不對" in maintenance.test_ai("claude", "", "")["text"]
    _fake_anthropic(monkeypatch, error=APIConnectionError())
    assert "連不上 Anthropic" in maintenance.test_ai("claude", "", "")["text"]
    _fake_anthropic(monkeypatch, error=RuntimeError())
    assert "RuntimeError" in maintenance.test_ai("claude", "", "")["text"]
