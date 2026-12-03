"""資料流向圖:資料從哪裡進來、經過哪些檔案、寫到哪張資料表或哪個出口。

節點有四種,由左到右:
  source  外部來源(HTTP 請求、檔案、環境變數、命令列、使用者輸入)
  module  專案裡的檔案(裡面有讀寫資料的函式)
  table   資料表
  sink    出口(回應、檔案、系統指令、對外連線、日誌…)
連線:來源 → 檔案(這個檔案的函式讀它)、資料表 → 檔案(讀)、檔案 → 資料表(寫)、檔案 → 檔案(函式呼叫)、檔案 → 出口。

全部從檢測結果算出來(函式的輸入輸出、資料表的讀寫者、函式呼叫),所以舊的檢測紀錄也畫得出來。
哪個函式讀寫哪張表是從程式裡的 SQL 字串與 ORM 模型推出來的;動態組出來的資料表名稱看不到。
"""
from __future__ import annotations

import math

from codereview.trust.reach import is_test_code

# 由左到右的五欄(介面用 Constants.tx 翻譯;tools/backend_labels.py 從這裡收集)
COLUMN_TITLES = {"source": "來源", "front": "處理(接收資料的檔案)", "back": "處理(被呼叫的檔案)", "table": "資料表", "sink": "出口"}
EDGE_KINDS = {"input": "外部來源", "read": "讀取資料表", "write": "寫入資料表", "call": "呼叫", "output": "出口"}
SOURCE_LABELS = {"http": "HTTP 請求", "user": "使用者輸入", "argv": "命令列參數", "env": "環境變數", "file": "讀取檔案"}
SINK_LABELS = {"db": "資料庫(看不出哪張表)", "file": "寫入檔案", "http": "回應與對外連線", "command": "系統指令",
               "code": "執行程式碼", "deserialize": "反序列化", "html": "HTML 輸出", "log": "日誌"}
MAX_MODULES = 60


def _short(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def enrich(flows: list[dict], schema: dict, symbols: dict, calls: list) -> list[dict]:
    """替每個函式加上:讀哪些資料表、寫哪些資料表、呼叫了哪些別的檔案的函式、被哪些檔案的函式呼叫。"""
    reads: dict[str, list[str]] = {}
    writes: dict[str, list[str]] = {}
    for table in schema.get("tables", []):
        for symbol in table.get("readers", []):
            reads.setdefault(symbol, []).append(table["name"])
        for symbol in table.get("writers", []):
            writes.setdefault(symbol, []).append(table["name"])
    # 函式呼叫:(檔案, 第幾個函式) → 名稱
    outgoing: dict[tuple[str, str], list[str]] = {}
    incoming: dict[tuple[str, str], list[str]] = {}
    for a_path, a_index, b_path, b_index in calls or []:
        try:
            a_name, b_name = symbols[a_path][a_index][0], symbols[b_path][b_index][0]
        except (KeyError, IndexError):
            continue
        if a_path == b_path:
            continue
        outgoing.setdefault((a_path, a_name), []).append(f"{_short(b_path)} 的 {b_name}")
        incoming.setdefault((b_path, b_name), []).append(f"{_short(a_path)} 的 {a_name}")
    out = []
    for flow in flows:
        names = sorted((row[0] for row in symbols.get(flow["path"], []) if flow["symbol"].endswith("." + row[0])),
                       key=len, reverse=True)
        key = (flow["path"], names[0] if names else flow["symbol"].rsplit(".", 1)[-1])
        out.append({**flow, "tablesRead": sorted(set(reads.get(flow["symbol"], []))),
                    "tablesWritten": sorted(set(writes.get(flow["symbol"], []))),
                    "callsOut": sorted(set(outgoing.get(key, [])))[:8], "calledBy": sorted(set(incoming.get(key, [])))[:8]})
    return out


class _Graph:
    """資料流圖的節點(檔案、來源、出口、資料表)與連線,邊讀每一個函式的資料流邊加。"""

    def __init__(self, schema: dict):
        self.modules: dict[str, dict] = {}
        self.sources: dict[str, dict] = {}
        self.sinks: dict[str, dict] = {}
        self.tables: dict[str, dict] = {t["name"]: {"id": "t:" + t["name"], "kind": "table", "label": t["name"],
                                                    "detail": f"{len(t.get('columns', []))} 個欄位", "fields": len(t.get("columns", [])),
                                                    "tainted": False,
                                                    "count": 0, "functions": []} for t in schema.get("tables", [])}
        self.edges: dict[tuple[str, str, str], dict] = {}

    def link(self, a: str, b: str, kind: str, tainted: bool, label: str) -> None:
        edge = self.edges.setdefault((a, b, kind), {"from": a, "to": b, "kind": kind, "tainted": False, "count": 0, "labels": []})
        edge["count"] += 1
        edge["tainted"] = edge["tainted"] or tainted
        if label not in edge["labels"] and len(edge["labels"]) < 6:
            edge["labels"].append(label)

    @staticmethod
    def _bump(nodes: dict[str, dict], key: str, fresh: dict, tainted: bool) -> dict:
        node = nodes.setdefault(key, fresh)
        node["count"] += 1
        node["tainted"] = node["tainted"] or tainted
        return node

    def add(self, flow: dict) -> None:
        """一個會碰到外部輸入、出口或資料表的函式:它的檔案,以及資料從哪來、往哪去。"""
        name = flow["symbol"].rsplit(".", 1)[-1]
        module = self._bump(self.modules, flow["path"], {"id": "m:" + flow["path"], "kind": "module",
                                                         "label": _short(flow["path"]), "detail": flow["path"],
                                                         "test": is_test_code(flow["path"]),
                                                         "tainted": False, "count": 0, "functions": []}, flow["tainted"])
        module["functions"].append({"symbol": flow["symbol"], "name": name, "line": flow["line"], "tainted": flow["tainted"],
                                    "say": flow.get("say", "")})
        for item in flow["inputs"]:
            if item["kind"] in SOURCE_LABELS:
                source = self._bump(self.sources, item["kind"], {"id": "s:" + item["kind"], "kind": "source",
                                                                 "label": SOURCE_LABELS[item["kind"]], "detail": "",
                                                                 "tainted": False, "count": 0, "functions": []}, item["tainted"])
                self.link(source["id"], module["id"], "input", item["tainted"] and flow["tainted"], name)
        known_table = bool(flow["tablesRead"] or flow["tablesWritten"])
        for item in flow["outputs"]:
            if item["kind"] == "db" and known_table:
                continue                                  # 知道是哪張表,就畫到那張表,不畫到「看不出哪張表」
            if item["kind"] in SINK_LABELS:
                sink = self._bump(self.sinks, item["kind"], {"id": "o:" + item["kind"], "kind": "sink",
                                                             "label": SINK_LABELS[item["kind"]], "detail": "",
                                                             "tainted": False, "count": 0, "functions": []}, item["tainted"])
                self.link(module["id"], sink["id"], "output", item["tainted"], name)
        self._add_tables(flow, module["id"], name)

    def _add_tables(self, flow: dict, module_id: str, name: str) -> None:
        for table in flow["tablesRead"]:
            if table in self.tables:
                self.tables[table]["count"] += 1
                self.link("t:" + table, module_id, "read", False, name)
        for table in flow["tablesWritten"]:
            if table in self.tables:
                self.tables[table]["count"] += 1
                self.link(module_id, "t:" + table, "write", flow["tainted"], name)

    def columns(self, kept: list[dict]) -> list[tuple[str, list[dict]]]:
        """由左到右:來源、接收資料的檔案、被呼叫的檔案(比較底層)、資料表、出口。沒有東西的欄不畫。"""
        edges = self.edges.values()
        called = {edge["to"] for edge in edges if edge["kind"] == "call"}
        callers = {edge["from"] for edge in edges if edge["kind"] == "call"}
        front = [m for m in kept if m["id"] not in called or m["id"] in callers and any(
            e["kind"] == "input" and e["to"] == m["id"] for e in edges)]
        front_ids = {id(m) for m in front}
        back = [m for m in kept if id(m) not in front_ids]
        used_tables = [t for t in self.tables.values() if t["count"]] + [t for t in self.tables.values() if not t["count"]]
        t = COLUMN_TITLES
        columns = [(t["source"], list(self.sources.values())), (t["front"], front), (t["back"], back),
                   (t["table"], used_tables), (t["sink"], list(self.sinks.values()))]
        return [(title, members) for title, members in columns if members]


def _touches(flow: dict) -> bool:
    """這個函式有沒有碰到外部輸入、出口或資料表(沒有的不畫)。"""
    return bool(flow["tablesRead"] or flow["tablesWritten"]
                or any(i["kind"] in SOURCE_LABELS for i in flow["inputs"])
                or any(o["kind"] in SINK_LABELS for o in flow["outputs"]))


def _place(columns: list[tuple[str, list[dict]]]) -> list[dict]:
    """每一欄排成一圈:2D 用 (欄, 列),3D 用欄當深度、同一欄的節點排成一個環。"""
    nodes = []
    for column, (_title, members) in enumerate(columns):
        count = len(members)
        for row, node in enumerate(members):
            angle = 2 * math.pi * row / max(count, 1)
            ring = 0 if count == 1 else 130 + 36 * math.sqrt(count)
            depth = (column - (len(columns) - 1) / 2) * 340
            nodes.append({**node, "column": column, "row": row, "x": column, "y": row,
                          "px": round(depth, 1), "py": round(ring * math.cos(angle), 1), "pz": round(ring * math.sin(angle), 1),
                          "functions": node["functions"][:30]})
    return nodes


def _edge_rows(edges: list[dict], nodes: list[dict], keep: set[str]) -> list[dict]:
    """畫得出來的連線(兩端都在圖上)。方向:每條線都是「資料從 from 流到 to」。兩個節點之間來回都有
    (例如同一個檔案對同一張表又讀又寫),或是函式呼叫(參數過去、結果回來),算雙向。"""
    index = {node["id"]: position for position, node in enumerate(nodes)}
    rows = [{**edge, "a": index[edge["from"]], "b": index[edge["to"]], "label": "、".join(edge["labels"])}
            for edge in edges if edge["from"] in index and edge["to"] in index and edge["from"] in keep and edge["to"] in keep]
    present = {(e["from"], e["to"]) for e in rows}
    for edge in rows:
        edge["twoWay"] = edge["kind"] == "call" or (edge["to"], edge["from"]) in present
    rows.sort(key=lambda e: (e["tainted"], e["count"]))
    return rows


def build(flows: list[dict], schema: dict, calls: list, hide_tests: bool = False) -> dict:
    """flows 要先經過 enrich()。回傳 {nodes, edges, columns, note}。節點有 2D 的 (x, y) 與 3D 的 (px, py, pz)。

    測試檔(tests/、test_*.py、fixtures/…)排在正式程式後面,檔案太多要省略時先省略測試(R7-1:
    大專案的「接收資料的檔案」整欄都是測試);hide_tests 時整個不畫,testModules 是有幾個測試檔。"""
    graph = _Graph(schema)
    test_paths = set()
    for flow in flows:
        if _touches(flow):
            if is_test_code(flow["path"]):
                test_paths.add(flow["path"])
                if hide_tests:
                    continue
            graph.add(flow)
    for a_path, _a, b_path, _b in calls or []:
        if a_path != b_path and a_path in graph.modules and b_path in graph.modules:
            graph.link("m:" + a_path, "m:" + b_path, "call", False, "")
    hidden = max(0, len(graph.modules) - MAX_MODULES)
    # 要省略時:有未驗證輸入的一定留著(有證據的不篩),其次正式程式、最後測試;畫的順序:正式程式在前
    kept = sorted(graph.modules.values(), key=lambda m: (not m["tainted"], m["test"], -m["count"], m["label"]))[:MAX_MODULES]
    kept.sort(key=lambda m: (m["test"], not m["tainted"], -m["count"], m["label"]))
    keep = {m["id"] for m in kept} | {n["id"] for n in [*graph.sources.values(), *graph.sinks.values(), *graph.tables.values()]}
    columns = graph.columns(kept)
    nodes = _place(columns)
    rows = _edge_rows(list(graph.edges.values()), nodes, keep)
    return {"nodes": nodes, "edges": rows, "columns": [{"title": title, "count": len(members)} for title, members in columns],
            "rows": max((len(members) for _title, members in columns), default=0), "hidden": hidden,
            "tables": sum(1 for t in graph.tables.values() if t["count"]), "tablesTotal": len(graph.tables),
            "testModules": len(test_paths), "testsHidden": bool(hide_tests and test_paths)}


def describe_node(graph: dict, node_id: str) -> dict:
    """點了一個節點:它的資料從哪來、往哪去。"""
    node = next((n for n in graph["nodes"] if n["id"] == node_id), None)
    if node is None:
        return {}
    by_id = {n["id"]: n for n in graph["nodes"]}
    kinds = EDGE_KINDS
    incoming = [{"label": by_id[e["from"]]["label"], "kind": kinds[e["kind"]], "via": e["label"], "tainted": e["tainted"],
                 "id": e["from"]} for e in graph["edges"] if e["to"] == node_id]
    outgoing = [{"label": by_id[e["to"]]["label"], "kind": kinds[e["kind"]], "via": e["label"], "tainted": e["tainted"],
                 "id": e["to"]} for e in graph["edges"] if e["from"] == node_id]
    return {**node, "incoming": incoming, "outgoing": outgoing}
