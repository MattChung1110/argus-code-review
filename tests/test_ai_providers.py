from codereview.ai.providers import FakeProvider, Usage, cost_of, make_provider
from codereview.ai.redact import mask_secrets


def test_mask_secrets_keeps_line_count():
    src = 'user = "bob"\npassword = "hunter22"\nkey = "AKIAABCDEFGHIJKLMNOP"\n'
    masked = mask_secrets(src)
    assert "hunter22" not in masked and "AKIAABCDEFGHIJKLMNOP" not in masked
    assert 'user = "bob"' in masked
    assert masked.count("\n") == src.count("\n")


def test_cost_and_usage():
    assert cost_of("claude-opus-5-5", 1_000_000, 100_000) == 6.0
    total = Usage()
    total.add(Usage(10, 5, 0.5))
    total.add(Usage(1, 1, 0.25))
    assert (total.input_tokens, total.output_tokens, total.cost_usd) == (11, 6, 0.75)


def test_fake_provider_records_calls():
    p = FakeProvider(lambda user: {"findings": []})
    data, usage = p.complete_json("sys", "hello", {})
    assert data == {"findings": []} and p.calls == ["hello"] and usage.input_tokens == 10


def test_make_provider_none():
    assert make_provider("none") is None
