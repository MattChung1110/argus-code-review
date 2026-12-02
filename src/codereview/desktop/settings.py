"""使用者設定(AI 供應者與模型),存成資料夾裡的 settings.json。"""
from __future__ import annotations

import http.client
import json
import os
import urllib.error
from pathlib import Path

from codereview.ai import keystore
from codereview.ai import catalog
from codereview.ai.providers import (DEFAULT_CLAUDE_MODEL, AIProvider, ClaudeProvider, OllamaProvider,
                                     OpenAICompatibleProvider, open_http)

AI_PARALLEL_FILES = 4        # 開關打開時,AI 審查同時送出幾個檔案

DEFAULTS = {
    "provider": "claude",
    "sidebar_collapsed": "0",          # 側邊欄收成只有圖示:"1" 是收起來
    "claude_model": DEFAULT_CLAUDE_MODEL,
    "ollama_model": "qwen2.5-coder:14b",
    "ollama_host": "http://127.0.0.1:11434",
    "cost_cap": "0",          # AI 費用上限(美元),0 表示不限
    "adversarial": "1",       # 深度檢測是否做反方審查
    "ai_parallel": "0",       # AI 審查同時送出好幾個檔案(比較快);預設關閉,一個一個送
    "ai_policy": "any",       # any:可以用雲端 AI;local:只准用這台電腦上的模型,程式碼不離開這台電腦
    "update_url": "",         # 檢查新版本讀的網址;空的用 GitHub Releases 的最新版本(也可以是 {version, build, url, notes} 的 JSON)
    "update_auto": "1",       # 啟動後自動檢查新版本(一天最多一次);0 是不自動檢查
    "update_checked": "",     # 上一次自動檢查的時間(ISO)
    "update_skip": "",        # 使用者略過的版本:這個版本不再提示
    "tour_done": "0",         # 第一次使用的導覽看過了沒
    "language": "auto",       # 介面語言:auto(跟著電腦,認不得用英文)、zh_TW、zh_CN、en、ja、ko、es、fr、de、pt_BR
    "keep_scans": "0",        # 每個專案保留完整紀錄的次數;更舊的只留摘要。0 表示全部保留(不清理)
    "keep_reports_days": "0", # 自動存的 HTML 報告保留幾天;0 表示不清理
    "keep_logs_days": "0",    # 每次檢測的執行紀錄檔保留幾天;0 表示不清理
    "ai_overrides": "{}",     # 其他 AI 供應者改過的網址與模型(JSON):{id: {base_url, model}}
    "custom_providers": "[]", # 使用者自己新增的 AI 供應者(JSON,OpenAI 相容):[{id, name, base_url, model}]
}
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "[::1]")


class PolicyBlocked(RuntimeError):
    """設定不允許把程式碼送到這個地方。"""
CLAUDE_MODELS = [
    {"value": "claude-opus-5-5", "text": "Claude Opus 5.5(最仔細)"},
    {"value": "claude-sonnet-5-5", "text": "Claude Sonnet 5.5(較快、較省)"},
    {"value": "claude-haiku-5-5", "text": "Claude Haiku 5.5(最快、最省)"},
]


class Settings:
    def __init__(self, path: Path | None):
        self.path = path
        self.values = dict(DEFAULTS)
        if path is not None and path.exists():
            try:
                stored = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                stored = {}
            if not isinstance(stored, dict):            # 檔案是合法的 JSON 但不是物件(例如 [] 或 null):當成沒有設定
                stored = {}
            self.values.update({k: v for k, v in stored.items() if k in DEFAULTS and isinstance(v, str)})

    def update(self, **changes: str) -> None:
        self.values.update({k: v.strip() for k, v in changes.items() if k in DEFAULTS and v.strip()})
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # 先寫暫存檔再換上:寫到一半斷電或磁碟滿,原本的設定(例如「只用本機模型」)不會變成空的
            temp = self.path.with_name(self.path.name + ".tmp")
            with open(temp, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(self.values, ensure_ascii=False, indent=2))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self.path)

    @property
    def cost_cap(self) -> float:
        try:
            return max(0.0, float(self.values["cost_cap"]))
        except ValueError:
            return 0.0

    @property
    def adversarial(self) -> bool:
        return self.values["adversarial"] != "0"

    @property
    def ai_parallel(self) -> int:
        """AI 審查同時送出幾個檔案。開關關著是 1(一個一個送);打開是 AI_PARALLEL_FILES 個。"""
        return AI_PARALLEL_FILES if self.values.get("ai_parallel", "0") == "1" else 1

    @property
    def local_only(self) -> bool:
        return self.values["ai_policy"] == "local"

    def make_provider(self, name: str | None = None, model: str | None = None) -> AIProvider:
        name = name or self.values["provider"]
        other = self.provider_info(name)
        if other is not None and (not self.local_only or other["local"]):
            return self._other_provider(other, model)
        if self.local_only:
            # 只准用本機模型:不管選了什麼供應者,都不會建立雲端的連線
            from urllib.parse import urlparse

            host = urlparse(self.values["ollama_host"]).hostname or ""
            if host not in LOCAL_HOSTS:
                raise PolicyBlocked(f"設定是「只用這台電腦上的模型」,但 Ollama 的位址 {self.values['ollama_host']} 不是這台電腦。"
                                    "請到設定把位址改回 http://127.0.0.1:11434,或改變 AI 政策。")
            # 指定了 Ollama 的模型就用它(和不限制時一樣);選了雲端供應者時傳進來的是雲端的模型名稱,改用設定的本機模型
            return OllamaProvider(model if name == "ollama" and model else self.values["ollama_model"],
                                  self.values["ollama_host"])
        if name == "ollama":
            return OllamaProvider(model or self.values["ollama_model"], self.values["ollama_host"])
        return ClaudeProvider(model or self.values["claude_model"])


    def provider_info(self, name: str) -> dict | None:
        """Claude、Ollama 以外的供應者(常用的與自訂的);不是的話回傳 None。"""
        if name in ("claude", "ollama", "", "none"):
            return None
        return catalog.find(name, self.values.get("custom_providers", "[]"), self.values.get("ai_overrides", "{}"))

    @staticmethod
    def _other_provider(info: dict, model: str | None) -> OpenAICompatibleProvider:
        key = os.environ.get(info["env"], "") if info.get("env") else ""
        return OpenAICompatibleProvider(info["id"], info["base_url"], model or info["model"], key or keystore.load(info["id"]),
                                        info["kind"])

    def providers(self) -> list[dict]:
        return catalog.all_providers(self.values.get("custom_providers", "[]"), self.values.get("ai_overrides", "{}"))


def provider_key_found(info: dict) -> bool:
    """這個供應者有沒有金鑰(環境變數或存在這台電腦);本機的服務不用金鑰。只看有沒有,不讀出內容。"""
    if info.get("local"):
        return True
    return bool(info.get("env") and os.environ.get(info["env"])) or keystore.exists(info["id"])


def claude_credentials_found() -> bool:
    """只檢查有沒有設定,不讀取也不顯示金鑰內容。"""
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return keystore.exists() or (Path.home() / ".config" / "anthropic").is_dir()


def ollama_models(host: str, timeout: float = 2.0) -> list[str] | None:
    """回傳本機 Ollama 已下載的模型;連不上回傳 None。"""
    try:
        with open_http(f"{host.rstrip('/')}/api/tags", timeout=timeout) as response:
            data = json.loads(response.read())
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
        # HTTPException:那個位址上的服務不是 HTTP,或回應到一半斷掉(BadStatusLine、IncompleteRead)
        return None
    # 那個位址上不一定是 Ollama:回應的格式不對就當成連不上
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list):
        return None
    return sorted(m["name"] for m in models if isinstance(m, dict) and isinstance(m.get("name"), str))
