"""AI 供應者:Claude(雲端)、Ollama(本機)、OpenAI 相容的服務(OpenAI、Gemini、Azure、Mistral…與自訂)、Fake(測試)。"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Protocol

PRICES = {  # 每百萬 tokens 的美元價格(輸入, 輸出)
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"


def open_http(target, timeout: float):
    """開啟一個 http 或 https 的位址。其他的(file://、ftp://、自訂的協定)一律拒絕,丟 ValueError。

    不用 urlopen:它預設連 file:// 都會開。這裡的開啟器只裝了 HTTP 與 HTTPS 兩種處理方式。
    target 可以是網址或 urllib.request.Request。
    """
    url = target.full_url if isinstance(target, urllib.request.Request) else str(target)
    if urllib.parse.urlsplit(url).scheme.lower() not in ("http", "https"):
        raise ValueError(f"只能連 http 或 https 的位址:{url[:80]}")
    opener = urllib.request.OpenerDirector()
    for handler in (urllib.request.HTTPHandler, urllib.request.HTTPSHandler,
                    urllib.request.HTTPDefaultErrorHandler, urllib.request.HTTPErrorProcessor):
        opener.add_handler(handler())
    return opener.open(target, timeout=timeout)


def cost_of(model: str, input_tokens: int, output_tokens: int) -> float:
    price = PRICES.get(model)
    if price is None:
        return 0.0
    return round((input_tokens * price[0] + output_tokens * price[1]) / 1_000_000, 6)


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cost_usd = round(self.cost_usd + other.cost_usd, 6)


class AIProvider(Protocol):
    name: str
    model: str

    def complete_json(self, system: str, user: str, schema: dict) -> tuple[dict, Usage]: ...


class FakeProvider:
    name = "fake"
    model = "fake"

    def __init__(self, handler: Callable[[str], dict]):
        self.handler = handler
        self.calls: list[str] = []

    def complete_json(self, system: str, user: str, schema: dict) -> tuple[dict, Usage]:
        self.calls.append(user)
        return self.handler(user), Usage(10, 5, 0.0)


class AIIncomplete(ValueError):
    """拿到回應之後才失敗(被截斷、不是合法 JSON、拒絕回答)。usage 是這次呼叫仍然花掉的用量,呼叫端要照算。"""

    def __init__(self, message: str, usage: "Usage | None" = None):
        super().__init__(message)
        self.usage = usage


class AIRefused(AIIncomplete):
    """模型拒絕回答(stop_reason 是 refusal)。"""


class ClaudeProvider:
    name = "claude"

    def __init__(self, model: str = DEFAULT_CLAUDE_MODEL, effort: str = "high"):
        import anthropic

        from codereview.ai import keystore

        # 環境變數優先;沒有設定時,使用「設定」頁儲存在本機的金鑰
        stored = "" if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") \
            else keystore.load()
        self.client = anthropic.Anthropic(api_key=stored) if stored else anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def complete_json(self, system: str, user: str, schema: dict) -> tuple[dict, Usage]:
        with self.client.beta.messages.stream(
            model=self.model,
            max_tokens=64000,
            system=system,
            messages=[{"role": "user", "content": user}],
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort,
                           "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            message = stream.get_final_message()
        usage = Usage(message.usage.input_tokens, message.usage.output_tokens,
                      cost_of(self.model, message.usage.input_tokens, message.usage.output_tokens))
        if message.stop_reason == "refusal":
            # 不能回傳「沒有問題」:呼叫端會把這個檔案當成審查過、乾淨,還會被快取。當成這個檔案這次沒有審查結果
            raise AIRefused("AI 拒絕審查這段內容,這個檔案這次沒有審查結果", usage)
        text = next((b.text for b in message.content if b.type == "text"), "")
        # 回應被截斷(用完輸出上限)或沒有文字時,內容不是完整的 JSON。講清楚原因,不要讓呼叫端只看到一個解析錯誤
        if message.stop_reason == "max_tokens" or not text.strip():
            raise AIIncomplete(f"AI 的回應不完整(結束原因:{message.stop_reason}),這個檔案這次沒有審查結果", usage)
        try:
            return json.loads(text), usage
        except ValueError as exc:
            raise AIIncomplete(f"AI 的回應不是合法的 JSON(結束原因:{message.stop_reason}):{exc}", usage) from exc


class OllamaProvider:
    name = "ollama"

    def __init__(self, model: str = "qwen2.5-coder:14b", host: str | None = None):
        self.model = model
        self.host = (host or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")

    def complete_json(self, system: str, user: str, schema: dict) -> tuple[dict, Usage]:
        body = json.dumps({
            "model": self.model, "stream": False, "format": schema,
            "options": {"temperature": 0},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }).encode("utf-8")
        request = urllib.request.Request(f"{self.host}/api/chat", data=body,
                                         headers={"Content-Type": "application/json"})
        with open_http(request, timeout=900) as response:
            data = json.loads(response.read())
        usage = Usage(data.get("prompt_eval_count", 0), data.get("eval_count", 0), 0.0)
        # 和 Claude 一樣:拿到回應之後才失敗的(被截斷、空的、不是 JSON)丟 AIIncomplete,附上用量
        content = (data.get("message") or {}).get("content", "")
        if data.get("done_reason") == "length" or not str(content).strip():
            raise AIIncomplete(f"AI 的回應不完整(結束原因:{data.get('done_reason')}),這個檔案這次沒有審查結果", usage)
        try:
            return json.loads(content), usage
        except ValueError as exc:
            raise AIIncomplete(f"AI 的回應不是合法的 JSON:{exc}", usage) from exc


class OpenAICompatibleProvider:
    """OpenAI 相容的 /chat/completions(第 32 代)。OpenAI、Gemini、Mistral、DeepSeek、Groq、xAI、OpenRouter、
    Together、Qwen、Kimi、GLM、LM Studio,以及使用者自己新增的都走這裡;Azure OpenAI 的網址與驗證不同。
    不是每家都支援 JSON schema:要求回一個 JSON 物件(json_object),並把 schema 寫在系統提示裡。
    費用:各家價格不同也常變,這裡算不出來,記成 0(介面會說明費用上限對它們不生效)。"""

    def __init__(self, provider_id: str, base_url: str, model: str, api_key: str = "", kind: str = "openai",
                 api_version: str = "2024-10-21"):
        self.name = provider_id
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.kind = kind
        self.api_version = api_version

    def _request(self, body: dict) -> urllib.request.Request:
        headers = {"Content-Type": "application/json"}
        if self.kind == "azure":
            url = f"{self.base_url}/openai/deployments/{urllib.parse.quote(self.model)}/chat/completions?api-version={self.api_version}"
            body = {k: v for k, v in body.items() if k != "model"}
            if self.api_key:
                headers["api-key"] = self.api_key
        else:
            url = f"{self.base_url}/chat/completions"
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
        return urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")

    def complete_json(self, system: str, user: str, schema: dict) -> tuple[dict, Usage]:
        instruction = system + "\n\nReply with exactly one JSON object (no Markdown) that matches this JSON schema:\n" \
            + json.dumps(schema, ensure_ascii=False)
        body = {"model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": instruction}, {"role": "user", "content": user}]}
        with open_http(self._request(body), timeout=900) as response:
            data = json.loads(response.read())
        counted = data.get("usage") or {}
        usage = Usage(int(counted.get("prompt_tokens", 0) or 0), int(counted.get("completion_tokens", 0) or 0), 0.0)
        choice = (data.get("choices") or [{}])[0]
        content = ((choice.get("message") or {}).get("content") or "").strip()
        if choice.get("finish_reason") == "length" or not content:
            raise AIIncomplete(f"AI 的回應不完整(結束原因:{choice.get('finish_reason')}),這個檔案這次沒有審查結果", usage)
        if content.startswith("```"):                      # 有的模型還是包了 ```json … ```
            content = content.strip("`").removeprefix("json").strip()
        try:
            return json.loads(content), usage
        except ValueError as exc:
            raise AIIncomplete(f"AI 的回應不是合法的 JSON:{exc}", usage) from exc


def make_provider(name: str, model: str | None = None) -> AIProvider | None:
    """命令列用:claude、ollama,或常用供應者的代號(openai、gemini…,金鑰從環境變數讀)。"""
    if name == "none":
        return None
    if name == "claude":
        return ClaudeProvider(model or DEFAULT_CLAUDE_MODEL)
    if name == "ollama":
        return OllamaProvider(model or "qwen2.5-coder:14b")
    from codereview.ai import catalog

    preset = catalog.find(name)
    if preset is not None:
        return OpenAICompatibleProvider(preset["id"], preset["base_url"], model or preset["model"],
                                        os.environ.get(preset["env"], "") if preset["env"] else "", preset["kind"])
    raise ValueError(f"未知的 AI 供應者:{name}")
