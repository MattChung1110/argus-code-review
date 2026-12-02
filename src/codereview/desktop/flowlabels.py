"""讓資料流看得懂:把函式歸到「功能」,並給每個函式一句中文說明。

只有函式的英文名稱時,不熟這個專案的人看不出它在做什麼。這裡依檔案位置把函式分到功能,
再依名稱裡的動詞和名詞推出一句說明。說明是「依名稱推測」的,畫面上會寫明。
"""
from __future__ import annotations

import re

GENERIC = {"views", "view", "routes", "route", "handlers", "handler", "controllers", "controller", "api", "apis",
           "main", "index", "app", "server", "endpoints", "urls", "resources", "service", "services", "__init__",
           "models", "model", "utils", "util", "helpers", "common", "core", "src", "lib"}

NOUNS = {
    "order": "訂單", "orders": "訂單", "user": "使用者", "users": "使用者", "account": "帳號", "accounts": "帳號",
    "auth": "登入與權限", "login": "登入", "logout": "登出", "session": "連線階段", "sessions": "連線階段",
    "payment": "付款", "payments": "付款", "billing": "帳務", "invoice": "發票", "invoices": "發票",
    "product": "商品", "products": "商品", "cart": "購物車", "checkout": "結帳", "inventory": "庫存",
    "stock": "庫存", "shipping": "出貨", "report": "報表", "reports": "報表", "customer": "客戶",
    "customers": "客戶", "admin": "後台管理", "search": "搜尋", "mail": "郵件", "mailer": "郵件", "email": "郵件",
    "notification": "通知", "notifications": "通知", "upload": "上傳", "uploads": "上傳", "download": "下載",
    "file": "檔案", "files": "檔案", "image": "圖片", "images": "圖片", "config": "設定", "settings": "設定",
    "db": "資料庫", "database": "資料庫", "cache": "快取", "log": "紀錄", "logs": "紀錄", "audit": "稽核紀錄",
    "webhook": "Webhook", "webhooks": "Webhook", "health": "健康檢查", "pricing": "價格", "price": "價格",
    "coupon": "優惠券", "coupons": "優惠券", "comment": "留言", "comments": "留言", "message": "訊息",
    "messages": "訊息", "profile": "個人資料", "password": "密碼", "token": "權杖", "tokens": "權杖",
    "role": "角色", "roles": "角色", "permission": "權限", "permissions": "權限", "task": "工作", "tasks": "工作",
    "job": "工作", "jobs": "工作", "backup": "備份", "export": "匯出", "import": "匯入", "csv": "CSV",
    "pdf": "PDF", "excel": "Excel", "cli": "命令列", "scripts": "腳本", "script": "腳本", "tests": "測試",
    "test": "測試", "data": "資料", "item": "項目", "items": "項目", "list": "清單", "detail": "明細",
    "details": "明細", "status": "狀態", "total": "總計", "count": "數量", "summary": "摘要", "history": "歷史",
    "category": "分類", "categories": "分類", "supplier": "供應商", "suppliers": "供應商", "tag": "標籤",
    "tags": "標籤", "page": "頁面", "request": "請求", "response": "回應", "query": "查詢", "result": "結果",
    "results": "結果", "connection": "連線", "template": "樣板", "schema": "結構", "migration": "遷移",
}

VERBS = {
    "get": "取得", "fetch": "取得", "load": "載入", "read": "讀取", "find": "尋找", "search": "搜尋", "list": "列出",
    "show": "顯示", "view": "檢視", "create": "建立", "add": "新增", "insert": "新增", "new": "建立",
    "register": "註冊", "update": "更新", "edit": "修改", "set": "設定", "change": "變更", "patch": "更新",
    "delete": "刪除", "remove": "移除", "destroy": "刪除", "clear": "清除", "save": "儲存", "store": "儲存",
    "write": "寫入", "export": "匯出", "import": "匯入", "send": "寄送", "notify": "通知", "check": "檢查",
    "validate": "驗證", "verify": "驗證", "parse": "解析", "render": "產生畫面", "build": "組出", "make": "產生",
    "generate": "產生", "calculate": "計算", "calc": "計算", "compute": "計算", "count": "計算數量",
    "login": "登入", "logout": "登出", "authenticate": "驗證身分", "authorize": "檢查權限", "upload": "上傳",
    "download": "下載", "run": "執行", "execute": "執行", "process": "處理", "handle": "處理", "init": "初始化",
    "setup": "設定", "start": "啟動", "stop": "停止", "open": "開啟", "close": "關閉", "connect": "連線",
    "sync": "同步", "backup": "備份", "restore": "還原", "convert": "轉換", "format": "整理格式", "is": "判斷是否",
    "has": "判斷有沒有", "can": "判斷能不能", "apply": "套用", "cancel": "取消", "pay": "付款", "refund": "退款",
    "ship": "出貨", "log": "記錄", "test": "測試", "main": "主程式",
}


def _words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return [w for w in re.split(r"[_\W]+", spaced.lower()) if w]


def _noun(word: str) -> str:
    return NOUNS.get(word, word)


def feature_of(path: str) -> tuple[str, str]:
    """回傳 (key, 顯示名稱)。key 是檔名;檔名太通用(views、routes…)時用上一層資料夾。"""
    # 空的片段(開頭的斜線、連續斜線)與 . 、.. 不是資料夾名稱
    parts = [p for p in path.replace("\\", "/").split("/") if p not in ("", ".", "..")] or [path or "?"]
    stem = parts[-1].rsplit(".", 1)[0] or parts[-1]          # .env 這種點開頭的檔名:用完整的檔名
    key = stem
    if stem.lower() in GENERIC:
        folders = [p for p in parts[:-1] if p.lower() not in GENERIC]
        key = folders[-1] if folders else stem
    words = _words(key)
    known = [NOUNS[w] for w in words if w in NOUNS]
    if known and len(known) == len(words):
        return key, f"{''.join(known)}({key})"
    return key, key


def title_of(symbol: str) -> str:
    """依函式名稱推一句中文說明,例如 list_orders → 列出訂單。推不出來時回傳空字串。"""
    name = symbol.rsplit(".", 1)[-1]
    words = _words(name)
    if not words:
        return ""
    verb = VERBS.get(words[0])
    rest = words[1:] if verb else words
    nouns = [w for w in rest if w not in ("by", "for", "from", "to", "of", "the", "a", "all", "with", "and", "in")]
    translated = [_noun(w) for w in nouns]
    if not verb and not any(w in NOUNS for w in nouns):
        return ""                                   # 完全看不懂的名稱就不硬翻
    body = "".join(t if re.search(r"[^\x00-\x7f]", t) else f" {t} " for t in translated).strip()
    body = re.sub(r"\s{2,}", " ", body)
    return ((verb or "") + (" " + body if body and body[0].isascii() else body)).strip()


def describe(flows: list[dict]) -> list[dict]:
    """替每個函式的資料流加上 feature、featureLabel、title。"""
    out = []
    for flow in flows:
        key, label = feature_of(flow["path"])
        out.append({**flow, "feature": key, "featureLabel": label, "title": title_of(flow["symbol"])})
    return out
