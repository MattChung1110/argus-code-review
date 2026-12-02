"""常用的 AI 供應者(Claude、Ollama 以外),以及使用者自己新增的。

這些服務幾乎都提供「OpenAI 相容」的介面(POST {網址}/chat/completions),所以用同一個連接方式;
Azure OpenAI 的網址與驗證方式不同,另外處理。模型名稱只是預設值,每個供應者都可以改成自己要的。
使用者自己新增的供應者(公司內部的閘道、還沒列在這裡的服務)也走 OpenAI 相容的介面。
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlparse

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "[::1]")

# id、顯示的名稱、網址、預設模型、環境變數(有設定就優先用)、金鑰的開頭(只用來提醒貼錯)、種類
PRESETS: list[dict] = [
    {"id": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1", "model": "gpt-5",
     "env": "OPENAI_API_KEY", "prefix": "sk-", "kind": "openai"},
    {"id": "gemini", "name": "Google Gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
     "model": "gemini-2.5-pro", "env": "GEMINI_API_KEY", "prefix": "AIza", "kind": "openai"},
    {"id": "azure", "name": "Azure OpenAI", "base_url": "https://YOUR-RESOURCE.openai.azure.com", "model": "gpt-5",
     "env": "AZURE_OPENAI_API_KEY", "prefix": "", "kind": "azure"},
    {"id": "mistral", "name": "Mistral", "base_url": "https://api.mistral.ai/v1", "model": "mistral-large-latest",
     "env": "MISTRAL_API_KEY", "prefix": "", "kind": "openai"},
    {"id": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat",
     "env": "DEEPSEEK_API_KEY", "prefix": "sk-", "kind": "openai"},
    {"id": "groq", "name": "Groq", "base_url": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b-versatile",
     "env": "GROQ_API_KEY", "prefix": "gsk_", "kind": "openai"},
    {"id": "xai", "name": "xAI Grok", "base_url": "https://api.x.ai/v1", "model": "grok-4",
     "env": "XAI_API_KEY", "prefix": "xai-", "kind": "openai"},
    {"id": "openrouter", "name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "model": "openrouter/auto",
     "env": "OPENROUTER_API_KEY", "prefix": "sk-or-", "kind": "openai"},
    {"id": "together", "name": "Together AI", "base_url": "https://api.together.xyz/v1",
     "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo", "env": "TOGETHER_API_KEY", "prefix": "", "kind": "openai"},
    {"id": "qwen", "name": "Qwen (Alibaba Cloud)", "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
     "model": "qwen-plus", "env": "DASHSCOPE_API_KEY", "prefix": "sk-", "kind": "openai"},
    {"id": "moonshot", "name": "Moonshot Kimi", "base_url": "https://api.moonshot.ai/v1", "model": "moonshot-v1-32k",
     "env": "MOONSHOT_API_KEY", "prefix": "sk-", "kind": "openai"},
    {"id": "zhipu", "name": "Zhipu GLM", "base_url": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4-plus",
     "env": "ZHIPUAI_API_KEY", "prefix": "", "kind": "openai"},
    {"id": "lmstudio", "name": "LM Studio (local)", "base_url": "http://127.0.0.1:1234/v1", "model": "",
     "env": "", "prefix": "", "kind": "openai"},
]
PRESET_IDS = {p["id"] for p in PRESETS}
# 設定頁直接列成卡片的常見服務(其他的在「更多 AI 服務」裡選);網址與模型都已經填好,只要貼金鑰
POPULAR = ("openai", "gemini", "deepseek")
CUSTOM_PREFIX = "custom:"
_SLUG = re.compile(r"[^a-z0-9]+")


def is_local(base_url: str) -> bool:
    """這個網址在這台電腦上(程式碼不會離開這台電腦)。"""
    return (urlparse(base_url).hostname or "") in LOCAL_HOSTS


def custom_list(raw: str) -> list[dict]:
    """設定裡存的自訂供應者(JSON 文字)。寫壞了當成沒有。"""
    try:
        items = json.loads(raw or "[]")
    except ValueError:
        return []
    out = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].startswith(CUSTOM_PREFIX) \
                and isinstance(item.get("name"), str) and isinstance(item.get("base_url"), str):
            out.append({"id": item["id"], "name": item["name"][:60], "base_url": item["base_url"],
                        "model": str(item.get("model", ""))[:120], "env": "", "prefix": "", "kind": "openai", "custom": True})
    return out


def overrides(raw: str) -> dict[str, dict]:
    """每個供應者改過的網址與模型:{id: {base_url, model}}。"""
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, dict)} if isinstance(data, dict) else {}


def all_providers(custom_raw: str, overrides_raw: str) -> list[dict]:
    """預設的與自訂的供應者,套上使用者改過的網址與模型。"""
    changed = overrides(overrides_raw)
    out = []
    for item in [*PRESETS, *custom_list(custom_raw)]:
        merged = {**item, "custom": bool(item.get("custom"))}
        for key in ("base_url", "model"):
            value = (changed.get(item["id"]) or {}).get(key)
            if isinstance(value, str) and value.strip():
                merged[key] = value.strip()
        merged["local"] = is_local(merged["base_url"])
        out.append(merged)
    return out


def find(provider_id: str, custom_raw: str = "[]", overrides_raw: str = "{}") -> dict | None:
    return next((p for p in all_providers(custom_raw, overrides_raw) if p["id"] == provider_id), None)


def new_custom_id(name: str, existing: list[dict]) -> str:
    slug = _SLUG.sub("-", name.lower()).strip("-")[:30] or "provider"
    taken = {p["id"] for p in existing}
    candidate, n = f"{CUSTOM_PREFIX}{slug}", 2
    while candidate in taken:
        candidate, n = f"{CUSTOM_PREFIX}{slug}-{n}", n + 1
    return candidate


def valid_base_url(url: str) -> bool:
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)
