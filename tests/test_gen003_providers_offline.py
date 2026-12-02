"""第 3 代第 8 輪:AI 供應者的回應處理(不連網、不花錢:用假的 Claude 用戶端與假的 Ollama 回應)。"""
from __future__ import annotations

import io
import json
from types import SimpleNamespace

import pytest

from codereview.ai import providers


class _Stream:
    def __init__(self, message):
        self.message = message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self.message


def _claude(message):
    """不經過 __init__(不建立真的用戶端、不讀金鑰),換上假的 stream。"""
    provider = object.__new__(providers.ClaudeProvider)
    provider.model, provider.effort = providers.DEFAULT_CLAUDE_MODEL, "high"
    calls = []

    def stream(**kwargs):
        calls.append(kwargs)
        return _Stream(message)

    provider.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    return provider, calls


def _message(text, stop="end_turn"):
    return SimpleNamespace(usage=SimpleNamespace(input_tokens=100, output_tokens=20), stop_reason=stop,
                           content=[SimpleNamespace(type="thinking", text=""), SimpleNamespace(type="text", text=text)])


def test_claude_json_answer_and_usage():
    provider, calls = _claude(_message('{"findings": []}'))
    data, usage = provider.complete_json("sys", "user", {"type": "object"})
    assert data == {"findings": []} and usage.input_tokens == 100 and usage.output_tokens == 20
    assert calls[0]["output_config"]["format"]["type"] == "json_schema" and calls[0]["thinking"] == {"type": "adaptive"}


@pytest.mark.parametrize("message, error", [
    (_message("", "refusal"), providers.AIRefused),
    (_message('{"findings": [', "max_tokens"), ValueError),
    (_message("   "), ValueError),
    (_message("not json"), ValueError),
])
def test_claude_unusable_answers_are_errors(message, error):
    provider, _ = _claude(message)
    with pytest.raises(error):
        provider.complete_json("sys", "user", {})


def test_refusal_keeps_the_usage():
    provider, _ = _claude(_message("", "refusal"))
    with pytest.raises(providers.AIRefused) as raised:
        provider.complete_json("sys", "user", {})
    assert raised.value.usage.input_tokens == 100


def test_ollama_answer(monkeypatch):
    sent = {}

    class _Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_open(request, timeout):
        sent["url"], sent["body"] = request.full_url, json.loads(request.data)
        return _Response(json.dumps({"message": {"content": '{"ok": true}'}, "prompt_eval_count": 7,
                                     "eval_count": 3}).encode("utf-8"))

    monkeypatch.setattr(providers, "open_http", fake_open)
    provider = providers.OllamaProvider("m", "http://127.0.0.1:11434/")
    data, usage = provider.complete_json("sys", "user", {"type": "object"})
    assert data == {"ok": True} and usage.input_tokens == 7 and usage.cost_usd == 0.0
    assert sent["url"] == "http://127.0.0.1:11434/api/chat" and sent["body"]["options"]["temperature"] == 0


def test_make_provider_and_costs():
    assert providers.make_provider("none") is None
    assert isinstance(providers.make_provider("ollama"), providers.OllamaProvider)
    with pytest.raises(ValueError):
        providers.make_provider("other")
    assert providers.cost_of("unknown-model", 1000, 1000) == 0.0
    total = providers.Usage(1, 2, 0.1)
    total.add(providers.Usage(3, 4, 0.2))
    assert (total.input_tokens, total.output_tokens, total.cost_usd) == (4, 6, 0.3)
