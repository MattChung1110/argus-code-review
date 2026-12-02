"""從程式碼推出資料庫結構:.sql 的 CREATE TABLE、SQLAlchemy 模型、Django 模型,以及程式裡的原生 SQL。

只讀取檔案,不連線任何資料庫。產出資料表清單(畫 ER 圖用)與結構上的問題。
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field

from codereview.models import Finding, Severity

# 名稱的每一段都可以帶引號:public."Order"、`shop`.`orders`(pg_dump、mysqldump 的寫法)
_SQL_QUALIFIED = r"((?:[`\"\[]?[\w]+[`\"\]]?\.)*[`\"\[]?[\w]+[`\"\]]?)"
_CREATE_TABLE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?" + _SQL_QUALIFIED + r"\s*\(", re.I)
_CREATE_INDEX = re.compile(r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?[\w`\"\[\].]+\s+ON\s+[`\"\[]?([\w.]+)[`\"\]]?\s*\(([^)]*)\)", re.I)
_REFERENCES = re.compile(r"REFERENCES\s+[`\"\[]?([\w.]+)[`\"\]]?\s*\(\s*[`\"\[]?(\w+)", re.I)
_TABLE_PK = re.compile(r"PRIMARY\s+KEY\s*\(([^)]*)\)", re.I)
_TABLE_FK = re.compile(r"FOREIGN\s+KEY\s*\(\s*[`\"\[]?(\w+)[`\"\]]?\s*\)\s*REFERENCES\s+[`\"\[]?([\w.]+)[`\"\]]?\s*\(\s*[`\"\[]?(\w+)", re.I)
_SQL_NAME = r"((?:[`\"\[]?[A-Za-z_]\w*[`\"\]]?\.)*[`\"\[]?[A-Za-z_]\w*)"      # 可以帶 schema:public.users
_SQL_READ = re.compile(r"\b(?:FROM|JOIN)\s+" + _SQL_NAME, re.I)
# ON DUPLICATE KEY UPDATE、FOR UPDATE(SKIP LOCKED、NOWAIT)的 UPDATE 不是「更新某張表」
_SQL_WRITE = re.compile(r"\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+" + _SQL_NAME, re.I)
# ON DUPLICATE KEY UPDATE、SELECT … FOR UPDATE 的 UPDATE 不是寫入資料表;中間的空白可以是換行縮排
_NOT_WRITE_UPDATE = re.compile(r"\b(?:KEY|FOR)\s+UPDATE\b", re.I)
_SQL_CTE = re.compile(r"(?:\bWITH(?:\s+RECURSIVE)?|,)\s+([A-Za-z_]\w*)\s*(?:\([^)]*\))?\s+AS\s*\(", re.I)
# 這些函式的括號裡也有 FROM,後面接的是欄位不是資料表:EXTRACT(YEAR FROM created_at)
_SQL_FROM_FUNCTIONS = re.compile(r"\b(?:EXTRACT|SUBSTRING|TRIM|OVERLAY|POSITION)\s*\([^()]*\)", re.I)
_SQL_LIKE = re.compile(r"^\s*(?:SELECT|INSERT|UPDATE|DELETE|WITH)\b", re.I)
_SQL_KEYWORDS = {"select", "where", "set", "values", "dual", "lateral", "unnest", "information_schema",
                 "skip", "nowait", "locked", "of"}
ORM_COLUMN_CALLS = {"Column", "mapped_column"}
DJANGO_RELATIONS = {"ForeignKey", "OneToOneField"}


@dataclass
class Column:
    name: str
    type: str = ""
    pk: bool = False
    fk: str = ""          # "資料表.欄位"
    indexed: bool = False
    nullable: bool = True

    def to_dict(self) -> dict:
        return {"name": self.name, "type": self.type, "pk": self.pk, "fk": self.fk,
                "indexed": self.indexed or self.pk, "nullable": self.nullable}


@dataclass
class Table:
    name: str
    source: str           # sql / sqlalchemy / django
    path: str
    line: int
    columns: list[Column] = field(default_factory=list)
    readers: set[str] = field(default_factory=set)
    writers: set[str] = field(default_factory=set)

    @property
    def has_pk(self) -> bool:
        return any(c.pk for c in self.columns)

    def to_dict(self) -> dict:
        return {"name": self.name, "source": self.source, "path": self.path, "line": self.line,
                "hasPk": self.has_pk, "columns": [c.to_dict() for c in self.columns],
                "readers": sorted(self.readers), "writers": sorted(self.writers)}


def sql_tables(sql: str) -> list[tuple[str, str]]:
    """一句 SQL 讀了、寫了哪些資料表:[(資料表, "read" 或 "write")]。

    帶 schema 的名稱取最後一段;WITH 定義的暫時名稱不算資料表;DELETE FROM t 只算寫入。
    """
    sql = _mask_sql(sql)
    temporary = {name.lower() for name in _SQL_CTE.findall(sql)}
    reading = _SQL_FROM_FUNCTIONS.sub(" ", re.sub(r"\bDELETE\s+FROM\b", "DELETE", sql, flags=re.I))
    found = []
    writing = _NOT_WRITE_UPDATE.sub(lambda m: " " * len(m.group()), sql)
    for mode, text, pattern in (("read", reading, _SQL_READ), ("write", writing, _SQL_WRITE)):
        for name in pattern.findall(text):
            table = name.split(".")[-1].strip('`"[]')
            if table.lower() not in _SQL_KEYWORDS and table.lower() not in temporary:
                found.append((table, mode))
    return found


def _mask_sql(text: str) -> str:
    """把 SQL 的註解換成空白、字串常值的內容換成 x。長度與換行都不變,所以位置和行號還對得上。

    之後找括號、逗號、資料表名稱時,就不會被註解或字串裡的符號騙到。
    """
    out, position, size = [], 0, len(text)
    mysql = _MYSQL_STYLE.search(text) is not None
    while position < size:
        ch = text[position]
        if text.startswith("--", position):
            end = text.find("\n", position)
            end = size if end < 0 else end
            out.append(" " * (end - position))
            position = end
        elif text.startswith("/*", position):
            end = text.find("*/", position + 2)
            end = size if end < 0 else end + 2
            out.append("".join("\n" if c == "\n" else " " for c in text[position:end]))
            position = end
        elif ch == "'":
            escaped = mysql or (position > 0 and text[position - 1] in "Ee"
                                and not (position > 1 and (text[position - 2].isalnum() or text[position - 2] == "_")))
            end = _sql_string_end(text, position, backslash=escaped)
            out.append("'" + "".join("\n" if c == "\n" else "x" for c in text[position + 1:end]) + ("'" if end < size else ""))
            position = min(size, end + 1)
        else:
            out.append(ch)
            position += 1
    return "".join(out)


# 看得出是 MySQL 的寫法:反引號包起來的名稱、ENGINE=、/*! … */、AUTO_INCREMENT
_MYSQL_STYLE = re.compile(r"`|\bENGINE\s*=|/\*!|\bAUTO_INCREMENT\b", re.I)


def _sql_string_end(text: str, start: int, backslash: bool = False) -> int:
    """從 start 的單引號開始的字串常值,結尾那個單引號的位置(沒有結尾就是文字的長度)。

    '' 是字串裡的一個單引號。backslash:反斜線是不是跳脫字元(\' 不是結尾)。標準 SQL、SQLite、SQL Server
    與 PostgreSQL 的一般字串裡反斜線只是普通的字,所以預設不是;MySQL 的檔案與 PostgreSQL 的 E'…' 才是。
    """
    end = start + 1
    while end < len(text):
        if backslash and text[end] == "\\":
            end = min(len(text), end + 2)
        elif text.startswith("''", end):
            end += 2
        elif text[end] == "'":
            break
        else:
            end += 1
    return end


def _split_top_level(body: str) -> list[str]:
    parts, depth, current = [], 0, []
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    parts.append("".join(current).strip())
    return [p for p in parts if p]


def _sql_column(part: str) -> Column:
    """CREATE TABLE 裡的一個欄位定義,例如 `user_id INTEGER NOT NULL REFERENCES users(id)`。"""
    upper = part.upper()
    words = part.split()
    reference = _REFERENCES.search(part)
    return Column(name=words[0].strip('`"[]'), type=words[1] if len(words) > 1 else "",
                  pk="PRIMARY KEY" in upper, indexed="UNIQUE" in upper,
                  fk=f"{reference.group(1).split('.')[-1]}.{reference.group(2)}" if reference else "",
                  nullable="NOT NULL" not in upper and "PRIMARY KEY" not in upper)


def _table_key(name: str) -> str:
    """資料表名稱的鍵:取最後一段、去掉引號(CREATE、ALTER、INDEX 都用同一個)。"""
    return name.split(".")[-1].strip('`"[]')


def parse_sql(path: str, text: str) -> list[Table]:
    tables: dict[str, Table] = {}
    text = _mask_sql(text)          # 註解與字串裡的逗號、括號不能拿來切欄位
    for match in _CREATE_TABLE.finditer(text):
        depth, end = 1, match.end()
        while end < len(text) and depth:
            depth += text[end] == "("
            depth -= text[end] == ")"
            end += 1
        table = Table(_table_key(match.group(1)), "sql", path, text.count("\n", 0, match.start()) + 1)
        constraints = []                 # 表格層級的主鍵、外鍵:可能寫在欄位前面,等欄位都讀完再套用
        for part in _split_top_level(text[match.end():end - 1]):
            upper = part.upper()
            pk = _TABLE_PK.match(part) or (upper.startswith("CONSTRAINT") and _TABLE_PK.search(part))
            fk = _TABLE_FK.search(part) if upper.startswith(("FOREIGN", "CONSTRAINT")) else None
            if pk or fk:
                constraints.append((pk, fk))
            elif not re.match(r"(?:UNIQUE|CHECK|KEY|INDEX|CONSTRAINT)\b(?!_)", upper):      # 要是完整的關鍵字;key_id、checksum 是欄位
                table.columns.append(_sql_column(part))
        for pk, fk in constraints:
            _apply_constraint(table, pk, fk)
        tables[table.name] = table
    # pg_dump 與許多遷移工具另外用 ALTER TABLE … ADD CONSTRAINT … PRIMARY KEY / FOREIGN KEY 加約束
    for match in _ALTER_CONSTRAINT.finditer(text):
        table = tables.get(_table_key(match.group(1)))      # 先切 schema 再去引號:public."Order"
        if table is None:
            continue
        # 同一句可以有好幾個 ADD(mysqldump、phpMyAdmin):依最外層的逗號切開,每一段各自套用
        for part in _split_top_level(match.group(2)):
            added = _ALTER_ADD.match(part.strip())
            if added:
                rest = added.group(1)
                _apply_constraint(table, _TABLE_PK.match(rest), _TABLE_FK.match(rest))
    for match in _CREATE_INDEX.finditer(text):
        table = tables.get(_table_key(match.group(1)))
        first = match.group(2).split(",")[0].strip(' `"[]')
        if table:
            for column in table.columns:
                column.indexed = column.indexed or column.name == first
    return list(tables.values())


_ALTER_CONSTRAINT = re.compile(
    r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?([\w`\"\[\].]+)\s+(ADD\b[^;]*)", re.I)
_ALTER_ADD = re.compile(r"ADD\s+(?:CONSTRAINT\s+[\w`\"\[\]]+\s+)?((?:PRIMARY\s+KEY|FOREIGN\s+KEY).*)", re.I | re.S)


def _apply_constraint(table: Table, pk, fk) -> None:
    """表格層級的主鍵或外鍵約束,套到已經讀到的欄位上。"""
    if pk:
        names = {n.strip(' `"[]') for n in pk.group(1).split(",")}
        for column in table.columns:
            column.pk = column.pk or column.name in names
    elif fk:
        for column in table.columns:
            if column.name == fk.group(1):
                column.fk = f"{fk.group(2).split('.')[-1]}.{fk.group(3)}"


def _call_name(node: ast.AST) -> str:
    return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""


def _keyword(call: ast.Call, name: str):
    for keyword in call.keywords:
        if keyword.arg == name and isinstance(keyword.value, ast.Constant):
            return keyword.value.value
    return None


def _django_meta(cls: ast.ClassDef) -> tuple[str | None, bool]:
    """內層 class Meta 裡的 (db_table, abstract)。"""
    table, abstract = None, False
    for stmt in cls.body:
        if not (isinstance(stmt, ast.ClassDef) and stmt.name == "Meta"):
            continue
        for item in stmt.body:
            if isinstance(item, ast.Assign) and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name) \
                    and isinstance(item.value, ast.Constant):
                if item.targets[0].id == "db_table":
                    table = str(item.value.value)
                elif item.targets[0].id == "abstract":
                    abstract = bool(item.value.value)
    return table, abstract


def _django_app(path: str) -> str:
    """Django 的 app 名稱:models.py 所在的資料夾,或 models 資料夾的上一層。看不出來回傳空字串。"""
    parts = path.replace("\\", "/").split("/")
    if "models" in parts[:-1]:
        position = parts.index("models")
        return parts[position - 1] if position else ""
    return parts[-2] if len(parts) > 1 and parts[-1] == "models.py" else ""


def _django_table(app: str, model: str) -> str:
    """Django 預設的資料表名稱:<app>_<模型名稱小寫>。看不出 app 時只用模型名稱。"""
    return f"{app}_{model.lower()}" if app else model.lower()


def _assignment(stmt: ast.stmt):
    """類別裡的一行「名稱 = 值」或「名稱: 型別 = 值」。回傳 (名稱, 值);不是這種寫法回傳 (None, None)。"""
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
        return stmt.targets[0].id, stmt.value
    if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
        return stmt.target.id, stmt.value
    return None, None


def _sqlalchemy_column(name: str, value: ast.Call) -> Column:
    """Column(...) 或 mapped_column(...) 定義的欄位。"""
    column = Column(name, pk=bool(_keyword(value, "primary_key")),
                    indexed=bool(_keyword(value, "index") or _keyword(value, "unique")),
                    nullable=_keyword(value, "nullable") is not False)
    for arg in value.args:
        if isinstance(arg, ast.Call) and _call_name(arg.func) == "ForeignKey" and arg.args \
                and isinstance(arg.args[0], ast.Constant):
            column.fk = ".".join(str(arg.args[0].value).split(".")[-2:])   # public.users.id → users.id
        elif not column.type:
            column.type = _call_name(arg.func if isinstance(arg, ast.Call) else arg)
    return column


def _django_column(name: str, value: ast.Call, called: str, app: str, own_table: str) -> Column:
    """models.XxxField(...)、ForeignKey(...)、OneToOneField(...) 定義的欄位。"""
    column = Column(name, type=called, pk=bool(_keyword(value, "primary_key")),
                    indexed=bool(_keyword(value, "db_index") or _keyword(value, "unique")),
                    nullable=bool(_keyword(value, "null")))
    if called in DJANGO_RELATIONS and value.args:
        to = value.args[0]
        related = str(to.value if isinstance(to, ast.Constant) else _call_name(to))
        if related == "self":
            column.fk = f"{own_table}.id"
        elif isinstance(to, ast.Constant) and "." in related:       # "別的 app.模型"
            column.fk = f"{_django_table(*related.rsplit('.', 1))}.id"
        else:
            column.fk = f"{_django_table(app, related.split('.')[-1])}.id"
        column.indexed = True      # Django 會自動替外鍵建索引
    return column


def _is_django_model(cls: ast.ClassDef) -> bool:
    """類別是不是直接繼承 models.Model。"""
    return "Model" in {_call_name(b) for b in cls.bases} and any(
        isinstance(b, ast.Attribute) and _call_name(b.value) == "models" for b in cls.bases)


def _column_of(name: str, value: ast.Call, is_django: bool, app: str, own_table: str) -> Column | None:
    """「名稱 = 某個呼叫(...)」如果是在定義欄位,回傳那個欄位;不是就回傳 None。"""
    called = _call_name(value.func)
    if called in ORM_COLUMN_CALLS:
        return _sqlalchemy_column(name, value)
    if is_django and (called.endswith("Field") or called in DJANGO_RELATIONS):
        return _django_column(name, value, called, app, own_table)
    return None


def _class_table(path: str, cls: ast.ClassDef, app: str) -> Table | None:
    """一個類別對應的資料表;不是 ORM 的模型(或是抽象模型)回傳 None。"""
    table_name, columns = None, []
    is_django = _is_django_model(cls)
    meta_table, abstract = _django_meta(cls) if is_django else (None, False)
    if abstract:
        return None                               # 抽象模型沒有自己的資料表
    own_table = meta_table or _django_table(app, cls.name)
    for stmt in cls.body:
        target, value = _assignment(stmt)
        if target == "__tablename__" and isinstance(value, ast.Constant):
            table_name = value.value
        elif isinstance(value, ast.Call):
            column = _column_of(target, value, is_django, app, own_table)
            if column is not None:
                columns.append(column)
    if table_name is None and is_django:
        table_name = own_table
        if not any(c.pk for c in columns):
            columns.insert(0, Column("id", "AutoField", pk=True, nullable=False))
    if not table_name:
        return None
    return Table(table_name, "django" if is_django else "sqlalchemy", path, cls.lineno, columns)


def _orm_tables(path: str, tree: ast.AST) -> list[Table]:
    app = _django_app(path)
    found = (_class_table(path, cls, app) for cls in ast.walk(tree) if isinstance(cls, ast.ClassDef))
    return [table for table in found if table is not None]


def _embedded_tables(path: str, tree: ast.AST) -> list[Table]:
    """程式裡的字串寫的 CREATE TABLE(第 29 代):db.execute("CREATE TABLE IF NOT EXISTS …")、executescript 的 SQL。
    真實專案裡很常見;只看 .sql 與 ORM 時,用到這些表的每一個查詢都被報成「找不到定義的資料表」。"""
    tables = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "TABLE" in node.value.upper() \
                and _CREATE_TABLE.search(node.value):
            for table in parse_sql(path, node.value):
                table.line = getattr(node, "lineno", 1) + table.line - 1
                tables.append(table)
    return tables


def _string_value(node: ast.AST) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "?" for v in node.values)
    if isinstance(node, ast.BinOp):
        return _string_value(node.left) + _string_value(node.right) if isinstance(node.op, ast.Add) \
            else _string_value(node.left)
    return ""


def analyze_python(path: str, text: str, module: str) -> tuple[list[Table], list[dict], list[Finding]]:
    """回傳 (ORM 資料表, 原生 SQL 使用紀錄, 問題)。使用紀錄:{table, mode, symbol, path, line}。"""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [], [], []
    lines = text.splitlines()
    usages: list[dict] = []
    findings: list[Finding] = []

    def visit(node: ast.AST, symbol: str, in_loop: bool) -> None:
        for child in ast.iter_child_nodes(node):
            child_symbol, child_loop = symbol, in_loop
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                child_symbol, child_loop = f"{symbol}.{child.name}", False
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
                # for 的「in 後面那一段」與 else 只執行一次:for row in conn.execute(...) 不是每一圈查一次。
                # 迴圈的內容(以及 while 的條件)才是每一圈都執行
                once = child is getattr(node, "iter", None) or child in node.orelse
                child_loop = in_loop if once else True
            if isinstance(child, ast.Call) and _call_name(child.func) in ("execute", "executemany", "raw", "text") \
                    and child.args:
                sql = _string_value(child.args[0])
                if _SQL_LIKE.match(sql):
                    for table, mode in sql_tables(sql):
                        usages.append({"table": table, "mode": mode, "symbol": symbol,
                                       "path": path, "line": child.lineno})
                    end = getattr(child, "end_lineno", child.lineno) or child.lineno
                    common = dict(source="dbschema", file_path=path, line_start=child.lineno, line_end=end,
                                  symbol=symbol, snippet="\n".join(lines[child.lineno - 1:end]))
                    if re.search(r"SELECT\s+\*", sql, re.I):
                        findings.append(Finding(
                            rule_id="DB004", category="performance", severity=Severity.LOW,
                            title="查詢使用 SELECT *", message="查詢沒有列出需要的欄位。",
                            risk="資料表加欄位後,查詢會多拿不需要的資料;依欄位順序取值的程式也可能壞掉。",
                            suggestion="明確列出需要的欄位。", **common))
                    if re.match(r"\s*(?:UPDATE\s+\S+\s+SET\b|DELETE\s+FROM\s+\S+)", sql, re.I) \
                            and not re.search(r"\bWHERE\b", sql, re.I):
                        findings.append(Finding(
                            rule_id="DB008", category="data-consistency", severity=Severity.HIGH,
                            title="程式裡的 UPDATE 或 DELETE 沒有 WHERE", message="這個敘述會影響整張資料表的每一筆資料。",
                            risk="執行後整張表的資料都會被改掉或刪掉,通常無法復原。",
                            suggestion="加上 WHERE 條件;如果真的要處理整張表,在註解寫明原因。", **common))
                    if child_loop and _call_name(child.func) != "text":
                        findings.append(Finding(
                            rule_id="DB005", category="performance", severity=Severity.MEDIUM,
                            title="在迴圈裡執行資料庫查詢", message="每跑一圈就查一次資料庫(N+1 查詢)。",
                            risk="資料一多,查詢次數跟著等比增加,頁面或批次會明顯變慢,也會拖累資料庫。",
                            suggestion="把迴圈外先查好需要的資料(IN 條件或 JOIN),或改用批次寫入 executemany。",
                            **common))
            visit(child, child_symbol, child_loop)

    visit(tree, module, False)
    return _orm_tables(path, tree) + _embedded_tables(path, tree), usages, findings


_SYSTEM_TABLES = {"sqlite_master", "sqlite_schema", "sqlite_temp_master", "sqlite_sequence", "sqlite_stat1", "dual"}
_SYSTEM_PREFIXES = ("information_schema.", "pg_catalog.", "pg_", "sys.", "mysql.", "performance_schema.")


def _system_table(name: str) -> bool:
    """資料庫自己的系統表與目錄:不會在專案的結構定義裡(第 29 代:真實專案裡 27 個 sqlite_master 被報成找不到定義)。"""
    lowered = name.lower().strip('`"[]')
    return lowered in _SYSTEM_TABLES or lowered.startswith(_SYSTEM_PREFIXES)


def build_schema(tables: list[Table], usages: list[dict]) -> tuple[dict, list[Finding]]:
    """合併各來源的資料表,標上讀寫它的函式,並檢查結構問題。"""
    merged: dict[str, Table] = {}
    for table in tables:
        merged.setdefault(table.name.lower(), table)
    findings: list[Finding] = []
    reported_unknown: set[tuple[str, str]] = set()
    for usage in usages:
        if _system_table(usage["table"]):
            continue                                   # 第 29 代:sqlite_master、information_schema… 是資料庫自己的
        table = merged.get(usage["table"].lower())
        if table is not None:
            (table.readers if usage["mode"] == "read" else table.writers).add(usage["symbol"])
        elif merged and (usage["table"].lower(), usage["path"]) not in reported_unknown:
            reported_unknown.add((usage["table"].lower(), usage["path"]))
            findings.append(Finding(
                rule_id="DB003", source="dbschema", category="data-consistency", severity=Severity.MEDIUM,
                title=f"程式用到找不到定義的資料表 {usage['table']}",
                message=f"SQL 裡用到資料表 {usage['table']},但專案的 .sql 與 ORM 模型裡都沒有它的定義。",
                risk="可能是打錯表名、表已經被移除,或結構定義沒有進版本控制;執行到這裡會失敗。",
                suggestion="確認資料表名稱;如果資料表確實存在,把它的建立語法或 ORM 模型加進專案。",
                file_path=usage["path"], line_start=usage["line"], line_end=usage["line"],
                symbol=usage["symbol"], snippet=usage["table"]))
    for table in merged.values():
        common = dict(source="dbschema", file_path=table.path, line_start=table.line, line_end=table.line)
        if not table.has_pk:
            findings.append(Finding(
                rule_id="DB001", category="data-consistency", severity=Severity.MEDIUM,
                title=f"資料表 {table.name} 沒有主鍵", message=f"{table.name} 的定義裡找不到主鍵。",
                risk="沒有主鍵就無法唯一指出一筆資料,容易出現重複資料,更新與刪除也可能影響到多筆。",
                suggestion="加上主鍵欄位(例如自動遞增的 id),或把能唯一識別資料的欄位設為主鍵。",
                snippet=f"TABLE {table.name}", **common))
        for column in table.columns:
            if column.fk and not column.indexed and not column.pk:
                findings.append(Finding(
                    rule_id="DB002", category="performance", severity=Severity.LOW,
                    title=f"外鍵 {table.name}.{column.name} 沒有索引",
                    message=f"{table.name}.{column.name} 參照 {column.fk},但這個欄位沒有索引。",
                    risk="用這個欄位 JOIN 或刪除被參照的資料時,資料庫必須掃過整張表。",
                    suggestion=f"替 {table.name}.{column.name} 建立索引。",
                    snippet=f"{table.name}.{column.name} -> {column.fk}", **common))
    relations = [{"from": t.name, "to": c.fk.split(".")[0], "column": c.name}
                 for t in merged.values() for c in t.columns if c.fk]
    schema = {"tables": [t.to_dict() for t in sorted(merged.values(), key=lambda t: t.name)],
              "relations": relations}
    return schema, findings
