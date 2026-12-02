"""Python 以外語言的資料流(第 19 代):同一個檔案裡,逐行追「外部輸入」流到「危險的地方」。

Python 用語法樹做完整的污點分析(dataflow/taint.py);其他語言先用輕量的做法:
  1. 來源:各語言的外部輸入(Express 的 req.query、PHP 的 $_GET、Spring 的 @RequestParam…)
  2. 傳遞:「變數 = 含有外部輸入或已污染變數的運算式」,這個變數也算污染(解構、+=、樣板字串都算)
  3. 淨化:parseInt、Number、encodeURIComponent、intval、htmlspecialchars 這類函式包起來的不算
  4. 落點:SQL(要有字串相加或插值,參數化的不算)、系統指令、eval、HTML 輸出、檔案路徑、連線網址、轉址
  5. 第 3 輪起:同一個檔案裡,函式被呼叫時傳入污染的值,那個函式的參數也算污染

不跨檔案、不追物件的欄位與陣列元素;函式的界線用寫法推測。所以報出來的一律是「需要人看」,
規則代號和 Python 的同一套(TAINT-SQL…),來源寫 taint-lite,可信度頁看得出是哪一種。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from codereview.ai.redact import mask_secrets
from codereview.models import Finding, Severity

KINDS = {
    "sql": ("TAINT-SQL", "外部輸入未經處理就組進 SQL", "CWE-89", Severity.HIGH,
            "使用者可以改寫查詢,讀出、修改或刪除資料(SQL 注入)。", "改用參數化查詢(? 或 $1 佔位符,值另外傳)。"),
    "cmd": ("TAINT-CMD", "外部輸入未經處理就當成系統指令執行", "CWE-78", Severity.HIGH,
            "使用者可以夾帶其他指令,在伺服器上執行任意程式。", "用參數陣列啟動程式、不經過 shell;或用白名單檢查輸入。"),
    "eval": ("TAINT-EVAL", "外部輸入被當成程式碼執行", "CWE-95", Severity.HIGH,
             "使用者給的字串會被當成程式執行,等於讓對方在伺服器或瀏覽器上執行任意程式。", "不要對外部資料做 eval;需要時用 JSON 解析。"),
    "xss": ("TAINT-XSS", "外部輸入直接寫進網頁", "CWE-79", Severity.MEDIUM,
            "使用者可以插入 <script>,在別人的瀏覽器上執行(XSS)。", "輸出前依位置跳脫(HTML、屬性、網址),或用會自動跳脫的樣板。"),
    "path": ("TAINT-PATH", "外部輸入直接當成檔案路徑", "CWE-22", Severity.HIGH,
             "使用者可以用 ../ 讀到或寫到其他檔案(路徑穿越)。", "只取檔名(basename)、限制在固定的資料夾,並確認解析後的路徑還在裡面。"),
    "ssrf": ("TAINT-SSRF", "外部輸入直接當成要連線的網址", "CWE-918", Severity.MEDIUM,
             "使用者可以讓伺服器去連內部網路的服務或雲端的中繼資料位址(SSRF)。", "只允許白名單裡的網域,並擋掉內部網段。"),
    "redirect": ("TAINT-REDIRECT", "外部輸入直接當成轉址的目的地", "CWE-601", Severity.MEDIUM,
                 "使用者可以做出看起來是你的網站、卻轉到釣魚網站的連結。", "只允許站內的相對路徑,或白名單裡的網址。"),
    "fmt": ("TAINT-FMT", "外部輸入被當成格式字串", "CWE-134", Severity.HIGH,
            "輸入裡的 %s、%n 會被當成格式:可以讀出記憶體的內容,%n 甚至能寫入記憶體。", "格式一律寫死:printf(\"%s\", input),不要 printf(input)。"),
}


@dataclass
class Language:
    sources: re.Pattern
    assign: re.Pattern                       # group("name") 是被指定的變數,group("value") 是右邊的運算式
    sanitizers: re.Pattern
    sinks: list[tuple[str, re.Pattern]]
    concat: str                              # 這個語言「把變數組進字串」的寫法,{v} 換成變數名稱
    function: re.Pattern | None = None       # group("name") 函式名稱,group("params") 參數
    param_sources: re.Pattern | None = None  # 參數本身就是外部輸入的寫法(Spring 的 @RequestParam)
    comment: tuple[str, ...] = ("//",)
    var: str = r"[A-Za-z_$][\w$]*"
    extras: dict = field(default_factory=dict)
    param_first: bool = False                # Go:參數是「名稱 型別」,名稱在前
    interpolation: str = ""                  # 雙引號字串裡會插入變數的寫法(Ruby 的 #{x}、Kotlin 的 $x)
    out_sources: re.Pattern | None = None    # C:把輸入寫進參數的函式(fgets(buf, …) 之後 buf 是外部輸入),group("name")
    copies: re.Pattern | None = None         # C:把內容複製進第一個參數的函式(strcpy、sprintf…),group("name")
    url_first: bool = False                  # 對外連線的第一個參數才是網址(fetch(url, {body}));其他參數是送出去的資料


_JS_SINKS = [
    # 第 26 代:child_process.exec( / shell.exec( 是系統指令,不是 SQL(原本先比對到 SQL,報成 SQL 注入)
    ("sql", re.compile(r"""(?<!child_process)(?<!\bshell)(?<!\bcp)\.(?:query|execute|raw|exec|run|all|get|prepare)\s*\(|\bsequelize\.query\s*\(|\bknex\.raw\s*\(""")),
    ("cmd", re.compile(r"""\b(?:exec|execSync|spawn|spawnSync|execFile)\s*\(|child_process""")),
    ("eval", re.compile(r"""\beval\s*\(|\bnew\s+Function\s*\(|\bset(?:Timeout|Interval)\s*\(\s*[^,(]*[`'"+]|\bvm\.run\w*\s*\(""")),
    ("xss", re.compile(r"""\bres\.(?:send|write|end)\s*\(|\.innerHTML\s*=|\.outerHTML\s*=|\bdocument\.write\s*\(|insertAdjacentHTML\s*\(""")),
    ("path", re.compile(r"""\bfs\.\w+\s*\(|\bres\.(?:sendFile|download)\s*\(|\bcreateReadStream\s*\(|\bpath\.join\s*\(""")),
    ("ssrf", re.compile(r"""\b(?:fetch|axios(?:\.\w+)?|got|request|http\.get|https\.get|needle)\s*\(""")),
    ("redirect", re.compile(r"""\bres\.redirect\s*\(|\b(?:window\.)?location(?:\.href)?\s*=(?!=)|location\.(?:assign|replace)\s*\(""")),
]

JAVASCRIPT = Language(
    sources=re.compile(r"""\b(?:req|request|ctx|ctx\.request)\.(?:query|body|params|headers|cookies|files)\b|"""
                       r"""\blocation\.(?:search|hash|href)\b|\bdocument\.(?:URL|cookie|referrer)\b|"""
                       r"""\bnew\s+URLSearchParams\s*\(|\bwindow\.name\b|\bprocess\.argv\b"""),
    assign=re.compile(r"""^\s*(?:(?:const|let|var)\s+)?(?P<name>[A-Za-z_$][\w$]*|\{[^}=]*\})\s*(?::\s*[\w<>\[\]|, ]+)?\s*(?:\+)?=(?!=)\s*(?P<value>.+)$"""),
    sanitizers=re.compile(r"""\b(?:parseInt|parseFloat|Number|Boolean|encodeURIComponent|encodeURI|escape|escapeHtml|"""
                          r"""sanitize\w*|DOMPurify\.sanitize|validator\.\w+|xss|mysql\.escape|sqlstring\.escape|"""
                          r"""path\.basename|uuidValidate|isValid\w*)\s*\("""),
    sinks=_JS_SINKS,
    concat=r"""(?:\$\{{[^}}]*\b{v}\b|\+\s*{v}\b|\b{v}\s*\+)""",
    function=re.compile(r"""^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s*\*?\s*(?P<name>[A-Za-z_$][\w$]*)\s*\((?P<params>[^)]*)\)|"""
                        r"""^\s*(?:export\s+)?(?:const|let|var)\s+(?P<name2>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\((?P<params2>[^)]*)\)\s*=>"""),
    url_first=True,
)

LANGUAGES: dict[str, Language] = {"javascript": JAVASCRIPT, "typescript": JAVASCRIPT}
# ---- 第 19 代第 4 輪:PHP ----
PHP = Language(
    sources=re.compile(r"""\$_(?:GET|POST|REQUEST|COOKIE|FILES|SERVER\s*\[\s*['"](?:HTTP_\w+|QUERY_STRING|REQUEST_URI|PATH_INFO)['"])|"""
                       r"""file_get_contents\(\s*['"]php://input|\$request->(?:input|get|query|post|all|route)\s*\(|"""
                       r"""\bRequest::(?:input|get|query)\s*\("""),
    assign=re.compile(r"""^\s*(?P<name>\$\w+)\s*\.?=(?!=)\s*(?P<value>.+?);?\s*$"""),
    sanitizers=re.compile(r"""\b(?:intval|floatval|boolval|htmlspecialchars|htmlentities|strip_tags|escapeshellarg|escapeshellcmd|"""
                          r"""mysqli_real_escape_string|pg_escape_\w+|basename|filter_var|filter_input|urlencode|rawurlencode|"""
                          r"""ctype_\w+|is_numeric|e)\s*\(|->quote\s*\(|\((?:int|float|bool)\)"""),
    sinks=[
        ("sql", re.compile(r"""\b(?:mysqli_query|mysql_query|pg_query|sqlite_query|mysqli_multi_query)\s*\(|->(?:query|exec|prepare|"""
                           r"""multi_query|select|statement|unprepared)\s*\(|\bDB::(?:raw|select|statement|unprepared)\s*\(""")),
        ("cmd", re.compile(r"""\b(?:system|exec|shell_exec|passthru|popen|proc_open|pcntl_exec)\s*\(|`[^`]*\$""")),
        ("eval", re.compile(r"""\b(?:eval|assert|create_function)\s*\(|\b(?:include|require)(?:_once)?\b""")),
        ("xss", re.compile(r"""^\s*(?:echo|print)\b|\bprintf\s*\(|<\?=""")),
        ("path", re.compile(r"""\b(?:file_get_contents|fopen|readfile|file|file_put_contents|unlink|copy|rename|opendir|scandir)\s*\(""")),
        ("ssrf", re.compile(r"""\bcurl_init\s*\(|CURLOPT_URL|\bfsockopen\s*\(|\bget_headers\s*\(""")),
        ("redirect", re.compile(r"""\bheader\s*\(\s*['"]Location\s*:""", re.IGNORECASE)),
    ],
    concat=r"""(?:\.\s*{v}\b|{v}\s*\.|"[^"]*{v}\b|\{{{v}\}})""",
    function=re.compile(r"""^\s*(?:(?:public|private|protected|static|final|abstract)\s+)*function\s+&?(?P<name>\w+)\s*\((?P<params>[^)]*)\)"""),  # argus: ignore[REDOS001] 每一段都要對到固定的關鍵字或符號,切法只有一種(第 19 代實測最壞情況 0.0001 秒)
    comment=("//", "#"),
    var=r"""\$\w+""",
)
LANGUAGES["php"] = PHP


# ---- 第 19 代第 5 輪:Java(Servlet、Spring) ----
JAVA = Language(
    sources=re.compile(r"""\b(?:request|req|httpRequest|servletRequest)\.(?:getParameter|getParameterValues|getHeader|getQueryString|"""
                       r"""getCookies|getInputStream|getReader|getPathInfo|getRequestURI)\s*\("""),
    assign=re.compile(r"""^\s*(?:final\s+)?(?:[\w.]+(?:<[^=;]*>)?(?:\[\])?\s+)?(?P<name>[A-Za-z_]\w*)\s*\+?=(?!=)\s*(?P<value>.+?);?\s*$"""),
    sanitizers=re.compile(r"""\b(?:Integer\.parseInt|Integer\.valueOf|Long\.parseLong|Long\.valueOf|Double\.parseDouble|"""
                          r"""UUID\.fromString|Encode\.for\w+|ESAPI\.encoder\(\)\.\w+|StringEscapeUtils\.escape\w+|HtmlUtils\.htmlEscape|"""
                          r"""FilenameUtils\.getName|URLEncoder\.encode|Jsoup\.clean|\w*[Ss]anitiz\w*|\w*[Vv]alidat\w*)\s*\("""),
    sinks=[
        ("sql", re.compile(r"""\.(?:executeQuery|executeUpdate|execute|addBatch|prepareStatement|prepareCall|createQuery|"""
                           r"""createNativeQuery|createSQLQuery|queryForObject|queryForList|queryForMap|query|update)\s*\(""")),
        ("cmd", re.compile(r"""Runtime\.getRuntime\(\)\.exec\s*\(|\bnew\s+ProcessBuilder\s*\(""")),
        ("eval", re.compile(r"""\b\w*[Ee]ngine\.eval\s*\(|\bGroovyShell\b.*\.evaluate\s*\(|\bSpelExpressionParser\b|\.parseExpression\s*\(""")),
        ("xss", re.compile(r"""\.getWriter\(\)\.(?:write|print|println|printf|append)\s*\(|\b(?:out|writer|pw)\.(?:print|println|write)\s*\(""")),
        ("path", re.compile(r"""\bnew\s+(?:File|FileInputStream|FileOutputStream|FileReader|FileWriter|RandomAccessFile)\s*\(|"""
                            r"""\b(?:Paths\.get|Path\.of|Files\.\w+)\s*\(""")),
        ("ssrf", re.compile(r"""\bnew\s+URL\s*\(|\bURI\.create\s*\(|\b\w*[Rr]estTemplate\.\w+\s*\(|\bHttpRequest\.newBuilder\s*\(|"""
                            r"""\bWebClient\b.*\.uri\s*\(""")),
        ("redirect", re.compile(r"""\.sendRedirect\s*\(|"redirect:"\s*\+""")),
    ],
    concat=r"""(?:\+\s*{v}\b|\b{v}\s*\+|\.append\(\s*{v}\b|String\.format\([^)]*\b{v}\b)""",
    function=re.compile(r"""^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:public|private|protected|static|final|synchronized|abstract)\s+)+"""  # argus: ignore[REDOS001] 每一段都要對到固定的關鍵字或符號,切法只有一種(第 19 代實測最壞情況 0.0001 秒)
                        r"""[\w.\[\]?]+(?:<[^<>]*(?:<[^<>]*>[^<>]*)?>)?(?:\[\])*\s+(?P<name>\w+)\s*\((?P<params>[^)]*)\)"""),
    param_sources=re.compile(r"""@(?:RequestParam|PathVariable|RequestBody|RequestHeader|CookieValue|ModelAttribute|"""
                             r"""QueryParam|PathParam|FormParam|HeaderParam)\b"""),
    var=r"""[A-Za-z_]\w*""",
)
LANGUAGES["java"] = JAVA


# ---- 第 19 代第 6 輪:Go(net/http、gin、echo)與 C#(ASP.NET) ----
GO = Language(
    sources=re.compile(r"""\br\.URL\.Query\(\)|\br\.(?:FormValue|PostFormValue|URL\.RawQuery|Body|Header\.Get|Cookie)\b|"""
                       r"""\bmux\.Vars\(\s*r\s*\)|\bc\.(?:Query|Param|PostForm|DefaultQuery|GetHeader|QueryParam|FormValue)\s*\("""),
    assign=re.compile(r"""^\s*(?:var\s+)?(?P<name>[A-Za-z_]\w*)(?:\s*,\s*[A-Za-z_]\w*)?(?:\s+[\w.*\[\]]+)?\s*(?::=|\+=|=(?!=))\s*(?P<value>.+)$"""),
    sanitizers=re.compile(r"""\b(?:strconv\.\w+|html\.EscapeString|template\.\w*Escape\w*|url\.(?:Query|Path)Escape|filepath\.Base|"""
                          r"""uuid\.Parse|\w*[Ss]anitiz\w*|\w*[Vv]alidat\w*)\s*\("""),
    sinks=[
        ("sql", re.compile(r"""\.(?:Query|QueryRow|QueryContext|QueryRowContext|Exec|ExecContext|Raw|Prepare)\s*\(""")),
        ("cmd", re.compile(r"""\bexec\.Command(?:Context)?\s*\(""")),
        ("xss", re.compile(r"""\bfmt\.Fprint(?:f|ln)?\s*\(\s*w\b|\bw\.Write\s*\(|\bio\.WriteString\s*\(\s*w\b|\bc\.(?:String|HTML|Data)\s*\(""")),
        ("path", re.compile(r"""\b(?:os\.(?:Open|OpenFile|ReadFile|Create|Remove|RemoveAll)|ioutil\.ReadFile|http\.ServeFile|"""
                            r"""filepath\.Join|c\.File)\s*\(""")),
        ("ssrf", re.compile(r"""\bhttp\.(?:Get|Post|Head|NewRequest(?:WithContext)?)\s*\(""")),
        ("redirect", re.compile(r"""\bhttp\.Redirect\s*\(|\bc\.Redirect\s*\(""")),
    ],
    concat=r"""(?:\+\s*{v}\b|\b{v}\s*\+|Sprintf\([^)]*\b{v}\b)""",
    function=re.compile(r"""^\s*func\s+(?:\([^)]*\)\s*)?(?P<name>\w+)\s*\((?P<params>[^)]*)\)"""),
    var=r"""[A-Za-z_]\w*""",
    param_first=True,
)
LANGUAGES["go"] = GO

CSHARP = Language(
    sources=re.compile(r"""\b(?:Request|HttpContext\.Request|context\.Request)\.(?:Query|Form|QueryString|Params|Cookies|Headers|Body|RouteValues)\b"""),
    assign=re.compile(r"""^\s*(?:(?:var|string|int|long|object|dynamic|[\w.]+(?:<[^=;]*>)?(?:\[\])?)\s+)?(?P<name>[A-Za-z_]\w*)\s*\+?=(?!=|>)\s*(?P<value>.+?);?\s*$"""),
    sanitizers=re.compile(r"""\b(?:int\.Parse|int\.TryParse|long\.Parse|Guid\.Parse|Guid\.TryParse|HtmlEncoder\.Default\.Encode|"""
                          r"""HttpUtility\.(?:Html|Url)Encode|WebUtility\.(?:Html|Url)Encode|Path\.GetFileName|Uri\.EscapeDataString|"""
                          r"""\w*[Ss]anitiz\w*|\w*[Vv]alidat\w*)\s*\("""),
    sinks=[
        ("sql", re.compile(r"""\bnew\s+(?:SqlCommand|NpgsqlCommand|MySqlCommand|SqliteCommand|OracleCommand)\s*\(|"""
                           r"""\.(?:ExecuteSqlRaw|ExecuteSqlRawAsync|FromSqlRaw|SqlQueryRaw|Query|QueryAsync|Execute|ExecuteAsync|"""
                           r"""QueryFirst\w*|QuerySingle\w*)\s*(?:<[^>]*>)?\s*\(|\.CommandText\s*=""")),
        ("cmd", re.compile(r"""\bProcess\.Start\s*\(|\bnew\s+ProcessStartInfo\s*\(|\.Arguments\s*=""")),
        ("xss", re.compile(r"""\bResponse\.WriteAsync\s*\(|\bResponse\.Write\s*\(|\bHtml\.Raw\s*\(|\bnew\s+HtmlString\s*\(|\bContent\s*\(""")),
        ("path", re.compile(r"""\bFile\.\w+\s*\(|\bnew\s+(?:FileStream|StreamReader|StreamWriter)\s*\(|\bPath\.Combine\s*\(|"""
                            r"""\bPhysicalFile\s*\(""")),
        ("ssrf", re.compile(r"""\.(?:GetAsync|PostAsync|GetStringAsync|SendAsync|GetStreamAsync)\s*\(|\bWebRequest\.Create\s*\(|"""
                            r"""\bnew\s+Uri\s*\(""")),
        ("redirect", re.compile(r"""\bRedirect(?:Permanent)?\s*\(|\bResponse\.Redirect\s*\(""")),
    ],
    concat=r"""(?:\+\s*{v}\b|\b{v}\s*\+|\{{{v}\}}|string\.Format\([^)]*\b{v}\b)""",
    function=re.compile(r"""^\s*(?:\[[^\]]*\]\s*)*(?:(?:public|private|protected|internal|static|async|virtual|override|sealed)\s+)+"""  # argus: ignore[REDOS001] 每一段都要對到固定的關鍵字或符號,切法只有一種(第 19 代實測最壞情況 0.0001 秒)
                        r"""[\w.\[\]?]+(?:<[^<>]*(?:<[^<>]*>[^<>]*)?>)?(?:\[\])*\s+(?P<name>\w+)\s*\((?P<params>[^)]*)\)"""),
    param_sources=re.compile(r"""\[From(?:Query|Body|Route|Form|Header)\b"""),
    var=r"""[A-Za-z_]\w*""",
)
LANGUAGES["csharp"] = CSHARP


# ---- 第 20 代第 2 輪:Ruby(Rails、Sinatra) ----
RUBY = Language(
    sources=re.compile(r"""\bparams\s*\[|\bparams\.(?:require|permit|fetch|dig)\b|\brequest\.(?:params|query_string|body|headers|"""
                       r"""cookies|env\s*\[)|\bcookies\s*\["""),
    assign=re.compile(r"""^\s*(?P<name>@?[a-z_]\w*)\s*(?:\+|\|\|)?=(?![=~>])\s*(?P<value>.+?)\s*$"""),
    sanitizers=re.compile(r"""\.to_i\b|\.to_f\b|\bInteger\s*\(|\bFloat\s*\(|\bERB::Util\.h\b|\bh\s*\(|\bCGI\.escape\w*|\bsanitize\s*\(|"""
                          r"""\bShellwords\.escape\b|\.shellescape\b|\bFile\.basename\b|\bActiveRecord::Base\.(?:sanitize_sql\w*|connection\.quote)\b|"""
                          r"""\.quote\s*\("""),
    sinks=[
        ("sql", re.compile(r"""\.(?:find_by_sql|where|order|group|having|joins|select|pluck|exists\?|execute|exec_query|"""
                           r"""select_all|select_value|count_by_sql)\s*\(?""")),
        ("cmd", re.compile(r"""\b(?:system|exec|spawn|IO\.popen|Open3\.\w+)\s*\(?|`[^`]*#\{|%x[\(\{\[]""")),
        ("eval", re.compile(r"""\b(?:eval|instance_eval|class_eval|module_eval)\s*\(?|\.(?:send|public_send|constantize)\s*\(?""")),
        ("xss", re.compile(r"""\brender\s+(?:html|inline|text):|\.html_safe\b|\braw\s*\(""")),
        ("path", re.compile(r"""\b(?:send_file|send_data)\s*\(?|\bFile\.(?:open|read|write|delete|readlines)\s*\(|\bIO\.read\s*\(""")),
        ("ssrf", re.compile(r"""\b(?:URI\.open|Net::HTTP\.get(?:_response)?|HTTParty\.\w+|Faraday\.\w+|RestClient\.\w+)\s*\(?|"""
                            r"""\bopen\s*\(\s*(?!['"])""")),
        ("redirect", re.compile(r"""\bredirect_to\s*\(?""")),
    ],
    concat=r"""(?:#\{{[^}}]*\b{v}\b|\+\s*{v}\b|\b{v}\s*\+)""",
    function=re.compile(r"""^\s*def\s+(?:self\.)?(?P<name>[a-z_]\w*[?!]?)\s*(?:\((?P<params>[^)]*)\))?"""),
    comment=("#",),
    var=r"""@?[a-z_]\w*""",
    interpolation=r"#\{[^}]*\}",
)
LANGUAGES["ruby"] = RUBY

# ---- 第 20 代第 3 輪:Kotlin(Spring、Ktor);來源、淨化、落點和 Java 一樣,變數宣告是 val / var ----
KOTLIN = Language(
    sources=re.compile(JAVA.sources.pattern + r"""|\bcall\.(?:parameters|receiveParameters|receiveText|request\.queryParameters)\b"""),
    assign=re.compile(r"""^\s*(?:(?:val|var)\s+)?(?P<name>[A-Za-z_]\w*)\s*(?::\s*[\w<>?, .]+)?\s*\+?=(?!=)\s*(?P<value>.+?)\s*$"""),
    sanitizers=re.compile(JAVA.sanitizers.pattern + r"""|\.toInt(?:OrNull)?\s*\(|\.toLong(?:OrNull)?\s*\("""),
    sinks=JAVA.sinks,
    concat=r"""(?:\$\{{[^}}]*\b{v}\b|\${v}\b|\+\s*{v}\b|\b{v}\s*\+)""",
    function=re.compile(r"""^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:public|private|protected|internal|override|suspend|open)\s+)*"""  # argus: ignore[REDOS001] 開頭固定、每一段要對到不同的字元或等號,第 20 代實測最壞情況 0.0002 秒
                        r"""fun\s+(?:<[^>]*>\s*)?(?P<name>\w+)\s*\((?P<params>[^)]*)\)"""),
    param_sources=JAVA.param_sources,
    var=r"""[A-Za-z_]\w*""",
    interpolation=r"\$\{[^}]*\}|\$[A-Za-z_]\w*",
)
LANGUAGES["kotlin"] = KOTLIN


# ---- 第 20 代第 5 輪:Rust(actix-web、axum、rocket) ----
RUST = Language(
    sources=re.compile(r"""\b(?:web::)?(?:Query|Path|Form|Json)\s*<|\breq\.(?:match_info|query_string|headers|uri)\s*\(|"""
                       r"""\bHttpRequest\b|\bstd::env::args\s*\("""),
    assign=re.compile(r"""^\s*let\s+(?:mut\s+)?(?P<name>[a-z_]\w*)(?:\s*:\s*[^=]+)?\s*=\s*(?P<value>.+?);?\s*$"""),
    sanitizers=re.compile(r"""\.parse::<\s*(?:i\d+|u\d+|f\d+|usize|isize|bool)\s*>\s*\(|\bUuid::parse_str\s*\(|\bhtml_escape::\w+|"""
                          r"""\bencode_text\s*\(|\bPath::new\([^)]*\)\.file_name\s*\(|\b\w*sanitiz\w*\s*\(|\b\w*validat\w*\s*\("""),
    sinks=[
        ("sql", re.compile(r"""\bsqlx::query(?:_as|_scalar)?(?:::<[^>]*>)?\s*\(|\.(?:execute|query|query_row|prepare|batch_execute)\s*\(|"""
                           r"""\bdiesel::sql_query\s*\(""")),
        ("cmd", re.compile(r"""\bCommand::new\s*\(""")),
        ("xss", re.compile(r"""\bHttpResponse::\w+\(\)\.body\s*\(|\bHtml\s*\(|\.content_type\([^)]*html[^)]*\)\.body\s*\(""")),
        ("path", re.compile(r"""\b(?:std::)?fs::(?:read|read_to_string|write|remove_file|File::open|File::create)\s*\(|"""
                            r"""\bFile::(?:open|create)\s*\(|\bNamedFile::open\s*\(""")),
        ("ssrf", re.compile(r"""\breqwest::(?:get|blocking::get)\s*\(|\bclient\.(?:get|post)\s*\(""")),
        ("redirect", re.compile(r"""\bRedirect::(?:to|temporary|permanent)\s*\(|header::LOCATION""")),
    ],
    concat=r"""(?:format!\s*\([^)]*\{{[^}}]*\}}[^)]*\b{v}\b|format!\s*\([^)]*\{{{v}\b|\+\s*&?{v}\b|\b{v}\s*\+)""",
    function=re.compile(r"""^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(?P<name>\w+)\s*(?:<[^>]*>)?\s*\((?P<params>[^)]*)\)"""),
    param_sources=re.compile(r"""\b(?:web::)?(?:Query|Path|Form|Json)\s*[<(]"""),
    var=r"""\b[a-z_]\w*""",
    param_first=True,
)
LANGUAGES["rust"] = RUST


# ---- 第 20 代第 6 輪:C、C++(命令列參數、環境變數、網路與標準輸入) ----
C_FAMILY = Language(
    sources=re.compile(r"""\bargv\s*\[|\bgetenv\s*\(|\bfgets\s*\(|\bgets\s*\(|\bscanf\s*\(|\brecv(?:from)?\s*\(|\bread\s*\(\s*(?:sock|fd|client|conn)\w*|"""
                       r"""\bstd::getline\s*\(|\bstd::cin\b|\bQueryString\b"""),
    assign=re.compile(r"""^\s*(?:(?:const|static|unsigned|signed|struct|auto)\s+)*(?:[A-Za-z_][\w:<>]*\s*[*&]*\s+[*&]*)?(?P<name>[A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*=(?!=)\s*(?P<value>.+?);?\s*$"""),  # argus: ignore[REDOS001] 開頭固定、每一段要對到不同的字元或等號,第 20 代實測最壞情況 0.0002 秒
    sanitizers=re.compile(r"""\b(?:atoi|atol|atoll|strtol|strtoul|strtoll|strtod|std::sto\w+|sqlite3_bind_\w+|mysql_real_escape_string|"""
                          r"""\w*[Ss]anitiz\w*|\w*[Vv]alidat\w*|\w*[Ee]scape\w*)\s*\("""),
    sinks=[
        ("cmd", re.compile(r"""\b(?:system|popen|_popen|execl|execlp|execle|execv|execvp|execve|ShellExecute\w*|WinExec|CreateProcess\w*)\s*\(""")),
        ("fmt", re.compile(r"""\b(?:printf|syslog|vprintf|wprintf)\s*\(|\b(?:fprintf|dprintf|vfprintf)\s*\(\s*\w+\s*,\s*(?=[A-Za-z_])|"""
                           r"""\b(?:sprintf|snprintf|vsnprintf)\s*\(\s*\w+\s*,\s*(?:\w+\s*,\s*)?(?=[A-Za-z_])""")),
        ("sql", re.compile(r"""\b(?:sqlite3_exec|sqlite3_prepare\w*|mysql_query|mysql_real_query|PQexec)\s*\(""")),
        ("path", re.compile(r"""\b(?:fopen|_wfopen|open|freopen|remove|unlink|rename|std::ifstream|std::ofstream|std::fstream)\s*[\(\s]""")),
    ],
    concat=r"""(?:\+\s*{v}\b|\b{v}\s*\+|strcat\s*\([^)]*\b{v}\b|sprintf\s*\([^)]*\b{v}\b)""",
    function=re.compile(r"""^(?:static\s+|inline\s+|extern\s+)*[A-Za-z_][\w:<>]*[\s*&]+(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^)]*)\)\s*\{?\s*$"""),  # argus: ignore[REDOS001] 開頭固定、每一段要對到不同的字元或等號,第 20 代實測最壞情況 0.0002 秒
    var=r"""[A-Za-z_]\w*""",
    out_sources=re.compile(r"""\b(?:fgets|gets)\s*\(\s*(?P<name>[A-Za-z_]\w*)|\brecv(?:from)?\s*\(\s*\w+\s*,\s*(?P<name2>[A-Za-z_]\w*)"""),
    copies=re.compile(r"""\b(?:strcpy|strncpy|strcat|strncat|sprintf|snprintf|memcpy|wcscpy)\s*\(\s*(?P<name>[A-Za-z_]\w*)\s*,"""),
)
LANGUAGES["c"] = C_FAMILY
LANGUAGES["cpp"] = C_FAMILY


# ---- 第 21 代第 6 輪:Scala(Play)與 Swift(Vapor) ----
SCALA = Language(
    sources=re.compile(r"""\brequest\.(?:getQueryString|queryString|body|headers|cookies)\b|\bparameter\s*\(\s*"|\bformParam\b"""),
    assign=re.compile(r"""^\s*(?:(?:val|var|lazy val)\s+)?(?P<name>[a-z_]\w*)\s*(?::\s*[\w\[\], .]+)?\s*=(?![=>])\s*(?P<value>.+?)\s*$"""),
    sanitizers=re.compile(r"""\.toInt\b|\.toLong\b|\.toIntOption\b|\bHtmlFormat\.escape\s*\(|\bURLEncoder\.encode\s*\(|\w*[Ss]anitiz\w*\s*\("""),
    sinks=[
        ("sql", re.compile(r"""\bSQL\s*\(|\.(?:executeQuery|executeUpdate|execute|prepareStatement)\s*\(|\bsql"[^"]*\#\$""")),
        ("cmd", re.compile(r"""\bProcess\s*\(|\bs"[^"]*"\s*\.\s*!|\.!!?\s*$|\bRuntime\.getRuntime\(\)\.exec\s*\(""")),
        ("xss", re.compile(r"""\bHtml\s*\(|\bOk\s*\(\s*s"[^"]*<""")),
        ("path", re.compile(r"""\bnew\s+(?:File|FileInputStream)\s*\(|\bSource\.fromFile\s*\(|\bPaths\.get\s*\(""")),
        ("ssrf", re.compile(r"""\bws\.url\s*\(|\bSource\.fromURL\s*\(|\bnew\s+URL\s*\(""")),
        ("redirect", re.compile(r"""\bRedirect\s*\(""")),
    ],
    concat=r"""(?:\$\{{[^}}]*\b{v}\b|\${v}\b|\+\s*{v}\b|\b{v}\s*\+)""",
    function=re.compile(r"""^\s*(?:(?:override|private|protected|final)\s+)*def\s+(?P<name>\w+)\s*(?:\[[^\]]*\])?\s*\((?P<params>[^)]*)\)"""),  # argus: ignore[REDOS001] 每一段都要對到固定的關鍵字,切法只有一種(第 21 代實測最壞情況 0.001 秒內)
    var=r"""\b[a-z_]\w*""",
    interpolation=r"\$\{[^}]*\}|\$[A-Za-z_]\w*",
    param_first=True,
)
LANGUAGES["scala"] = SCALA

SWIFT = Language(
    sources=re.compile(r"""\breq\.(?:query|parameters|content|headers|cookies|url)\b|\burl\.query(?:Items)?\b|\bURLComponents\s*\("""),
    assign=re.compile(r"""^\s*(?:let|var)\s+(?P<name>[a-z_]\w*)(?:\s*:\s*[\w\[\]?<>, .]+)?\s*=\s*(?P<value>.+?)\s*$"""),
    sanitizers=re.compile(r"""\bInt\s*\(|\bDouble\s*\(|\bUUID\s*\(\s*uuidString|\.addingPercentEncoding\s*\(|\w*[Ss]anitiz\w*\s*\(|\w*[Ee]scap\w*\s*\("""),
    sinks=[
        ("sql", re.compile(r"""\.(?:raw|execute|query)\s*\(\s*(?:SQLQueryString\s*\()?\s*"|\bsqlite3_exec\s*\(|\bsqlite3_prepare\w*\s*\(""")),
        ("cmd", re.compile(r"""\.arguments\s*=|\bProcess\s*\(\s*\)|\bNSTask\b""")),
        ("eval", re.compile(r"""\bevaluateJavaScript\s*\(|\bNSExpression\s*\(\s*format\s*:""")),
        ("xss", re.compile(r"""\bloadHTMLString\s*\(|\bResponse\s*\([^)]*body\s*:""")),
        ("path", re.compile(r"""\bFileManager\.default\.(?:contents|createFile|removeItem)\s*\(|\bURL\s*\(\s*fileURLWithPath\s*:|\bString\s*\(\s*contentsOfFile\s*:""")),
        ("ssrf", re.compile(r"""\bURL\s*\(\s*string\s*:|\bclient\.(?:get|post)\s*\(""")),
        ("redirect", re.compile(r"""\breq\.redirect\s*\(\s*to\s*:""")),
    ],
    concat=r"""(?:\\\([^)]*\b{v}\b|\+\s*{v}\b|\b{v}\s*\+)""",
    function=re.compile(r"""^\s*(?:(?:public|private|internal|fileprivate|static|override|@\w+)\s+)*func\s+(?P<name>\w+)\s*(?:<[^>]*>)?\s*\((?P<params>[^)]*)\)"""),  # argus: ignore[REDOS001] 每一段都要對到固定的關鍵字,切法只有一種(第 21 代實測最壞情況 0.001 秒內)
    var=r"""\b[a-z_]\w*""",
    interpolation=r"\\\([^)]*\)",
    param_first=True,
)
LANGUAGES["swift"] = SWIFT


# 只有這幾種落點要求「組進字串」才算:參數化查詢、參數陣列的指令是安全的寫法
NEEDS_CONCAT = {"sql", "cmd"}


def _code(line: str, language: Language) -> str:
    stripped = line.strip()
    return "" if not stripped or stripped.startswith((*language.comment, "*", "/*")) else line


def _names(target: str, language: Language) -> list[str]:
    """被指定的變數:一般的名稱,或解構 { a, b: c } 裡的每一個。"""
    if target.startswith("{"):
        return [part.split(":")[-1].split("=")[0].strip() for part in target.strip("{}").split(",") if part.strip()]
    return [target]


def _mentions(text: str, names: set[str]) -> str:
    """這段文字用到了哪一個污染的變數(用到多個時回傳第一個);沒有回傳空字串。"""
    for name in names:
        if re.search(rf"(?<![\w$.]){re.escape(name)}(?![\w$])", text):
            return name
    return ""


@dataclass
class _State:
    tainted: dict[str, tuple[int, str]] = field(default_factory=dict)     # 變數 → (第幾行、從哪裡來)
    built: set[str] = field(default_factory=set)                          # 用外部輸入「組出來的字串」(整個傳給 query 也算)


def findings(path: str, text: str, language_name: str) -> list[Finding]:
    language = LANGUAGES.get(language_name)
    if language is None:
        return []
    lines = text.splitlines()
    params = _params_by_function(lines, language)
    # 第 3 輪:同一個檔案裡跨函式。先走一次,記下「呼叫哪個函式時第幾個參數傳了外部輸入」;
    # 再走一次,那些參數一開始就算污染。被汙染的參數又傳給下一個函式時,多走幾次(最多 3 次)
    calls: dict[str, dict[str, str]] = {}
    out: list[Finding] = []
    for _ in range(3):
        out, found = _walk(path, lines, language, calls, params)
        if all(set(v) <= set(calls.get(k, {})) for k, v in found.items()):
            break
        for name, hit in found.items():
            calls.setdefault(name, {}).update(hit)
    return out


def _params_by_function(lines: list[str], language: Language) -> dict[str, list[str]]:
    out = {}
    for raw in lines:
        line = _code(raw, language)
        started = _function_start(line, language) if line else None
        if started is not None and _function_name(line, language):
            out[_function_name(line, language)] = [name for name, _origin in started]
    return out


def _walk(path: str, lines: list[str], language: Language, calls: dict, params: dict):
    """走一次整個檔案。回傳 (問題, {函式: {參數: 從哪裡來}})。"""
    out: list[Finding] = []
    found: dict[str, dict[str, str]] = {}
    members = _members(lines, language)                                    # 第 29 代:成員在同一個類別的其他方法裡也算
    state = _State(tainted=dict(members))
    for number, raw in enumerate(lines, 1):
        line = _code(raw, language)
        if not line or len(line) > 1000:
            continue
        started = _function_start(line, language)
        if started is not None:
            state = _State(tainted=dict(members))                          # 進到新的函式:上一個函式的變數不算(成員照算)
            passed = calls.get(_function_name(line, language), {})
            for param, origin in started:
                if param in passed or origin:
                    state.tainted[param] = (number, origin or passed[param])
        out += _sink(path, number, line, state, language)
        for name, hit in _call_hits(number, line, state, language, params).items():
            found.setdefault(name, {}).update(hit)
        _propagate(number, line, state, language)
    return out, found


def _call_hits(number: int, line: str, state: _State, language: Language, params: dict) -> dict[str, dict[str, str]]:
    """這一行呼叫了同一個檔案裡的函式,而且某個參數傳了外部輸入或污染的變數:{函式: {參數: 說明}}。"""
    out: dict[str, dict[str, str]] = {}
    if not params or "(" not in line:
        return out
    declared = _function_name(line, language) if language.function and language.function.search(line) else ""
    for match in _call_pattern(tuple(sorted(params))).finditer(line):
        name = match.group(1)
        if name == declared:
            continue                                                       # 函式自己的宣告那一行
        names = params[name]
        for index, arg in enumerate(_arguments(line[match.end() - 1:])):
            if index >= len(names) or language.sanitizers.search(arg):
                continue
            used = _mentions(arg, set(state.tainted))
            direct = language.sources.search(arg)
            if used or direct:
                origin = direct.group(0) if direct else state.tainted[used][1]
                out.setdefault(name, {})[names[index]] = f"第 {number} 行呼叫 {name} 時傳入的 {origin}"
    return out


@lru_cache(maxsize=64)
def _call_pattern(names: tuple[str, ...]) -> re.Pattern:
    """同一個檔案裡所有函式名稱合成一個樣式:每一行只比對一次,不是每個函式比對一次(大檔案會慢)。"""
    return re.compile(r"(?<![\w$.])(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\s*\(")


def _arguments(text: str) -> list[str]:
    """從左括號開始,切出同一層的每一個參數(參數裡可以有括號、字串)。"""
    args, depth, quote, current = [], 0, "", []
    for index, ch in enumerate(text[1:], 1):
        if quote:
            quote = "" if ch == quote and text[index - 1] != "\\" else quote
        elif ch in "'\"`":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif ch == "," and depth == 0:
            args.append("".join(current))
            current = []
            continue
        current.append(ch)
    args.append("".join(current))
    return args


def _function_name(line: str, language: Language) -> str:
    match = language.function.search(line) if language.function else None
    groups = match.groupdict() if match else {}
    return groups.get("name") or groups.get("name2") or ""


def _function_start(line: str, language: Language) -> list[tuple[str, str]] | None:
    """這一行開始一個函式時,回傳 [(參數, 參數本身是外部輸入時的說明)];不是函式開頭回傳 None。"""
    match = language.function.search(line) if language.function else None
    if not match:
        return None
    groups = match.groupdict()
    params = groups.get("params") if groups.get("params") is not None else groups.get("params2") or ""
    out = []
    for part in params.split(","):
        origin = ""
        if language.param_sources is not None and language.param_sources.search(part):
            origin = part.strip()[:60]
        name = re.findall(language.var, re.sub(r"@\w+(?:\([^)]*\))?|:\s*[\w<>\[\]|. ]+$|=.*$", "", part))
        if name:
            out.append((name[0] if language.param_first else name[-1], origin))
    return out


def _out_sources(number: int, line: str, state: _State, language: Language) -> None:
    """C:fgets(buf, …)、recv(sock, buf, …) 之後 buf 是外部輸入;strcpy(dst, 污染的值) 之後 dst 也是。"""
    if language.out_sources is not None:
        for match in language.out_sources.finditer(line):
            target = match.group("name") or match.groupdict().get("name2")
            state.tainted[target] = (number, match.group(0).split("(")[0].strip())
    if language.copies is not None:
        for match in language.copies.finditer(line):
            call = line[match.start():]
            rest = ",".join(_arguments(call[call.index("("):])[1:])
            used = _mentions(_without_literals(rest, language), set(state.tainted))
            direct = language.sources.search(rest)
            if used or direct:
                state.tainted[match.group("name")] = (number, direct.group(0) if direct else state.tainted[used][1])
                state.built.add(match.group("name"))


# 第 29 代:物件的欄位與類別的成員。this.name = req.query.n、$this->name = $_GET['n']、@name = params[:n]、
# self.name = …;成員在同一個類別的其他方法裡也算(檔案開頭先找一次直接放外部輸入的成員)。
# 一般物件的欄位(user.name = req.body.n):整個物件算污染,之後用到 user 的地方都算
_MEMBER = re.compile(r"""^\s*(?P<name>(?:this|self)\.[A-Za-z_]\w*|\$this->[A-Za-z_]\w*|@[A-Za-z_]\w*)\s*\+?=(?!=)\s*(?P<value>.+?);?\s*$""")
_FIELD = re.compile(r"""^\s*(?P<base>[A-Za-z_$][\w$]*)(?:\.[A-Za-z_$][\w$]*|\[[^\][]{1,200}\])+\s*=(?!=)\s*(?P<value>.+?);?\s*$""")  # argus: ignore[REDOS001] 每一段以 . 或 [ 開頭、括號裡不能再有括號,切法只有一種;只看 1000 字以內的行,第 29 代實測最壞 0.003 秒
_MEMBER_KEY = re.compile(r"^(?:this\.|self\.|\$this->|@)")


def _members(lines: list[str], language: Language) -> dict[str, tuple[int, str]]:
    """直接放進外部輸入的成員:{this.name: (第幾行, 從哪裡來)}。"""
    out = {}
    for number, raw in enumerate(lines, 1):
        member = _MEMBER.match(raw) if len(raw) <= 1000 else None
        if member and not language.sanitizers.search(member.group("value")):
            source = language.sources.search(_without_literals(member.group("value"), language))
            if source:
                out.setdefault(member.group("name"), (number, source.group(0)))
    return out


def _propagate_fields(number: int, line: str, state: _State, language: Language) -> None:
    """成員(this.x = …)與一般物件的欄位(user.name = …)。"""
    member = _MEMBER.match(line)
    field_ = None if member else _FIELD.match(line)
    hit = member or field_
    if not hit:
        return
    target = member.group("name") if member else field_.group("base")
    value = hit.group("value")
    code = _without_literals(value, language)
    source = language.sources.search(code)
    used = _mentions(code, set(state.tainted) - {target})
    if language.sanitizers.search(value):
        if member:
            state.tainted.pop(target, None)
        return
    if source or used:
        state.tainted[target] = (number, source.group(0) if source else state.tainted[used][1])
    elif member:
        state.tainted.pop(target, None)                                    # 成員重新指定成別的值;物件的欄位不影響整個物件


# 第 31 代:真實專案常見、原本漏掉或誤報的寫法
_HANDLER = re.compile(r"""\(\s*\{(?P<names>[^}]{1,200})\}\s*,\s*(?:res|reply|response|ctx|h)\b""")   # ({ query, body }, res) =>
_REQUEST_PARTS = {"query", "body", "params", "headers", "cookies", "files"}
_APPEND = re.compile(r"""^\s*(?P<target>[A-Za-z_$][\w$]*)\.(?:append|push|write|concat|add)\s*\((?P<value>.+)\)\s*;?\s*$""")
_ALLOWLIST = re.compile(r"""\bif\s*\(\s*!\s*(?:\[[^\]]{0,300}\]|/[^/\n]{1,200}/[a-z]*)\.(?:includes|test)\s*\(\s*(?P<name>[\w$.]+)\s*\)\s*\)\s*\{?\s*(?:return|throw)\b""")


def _special_forms(number: int, line: str, state: _State, language: Language) -> bool:
    """解構的請求、白名單檢查、append 組字串。處理了回傳 True。"""
    allow = _ALLOWLIST.search(line)
    if allow:
        state.tainted.pop(allow.group("name"), None)               # if (!['id','name'].includes(col)) return:之後只會是清單裡的值
        state.built.discard(allow.group("name"))
        return True
    handler = _HANDLER.search(line) if language is JAVASCRIPT else None
    if handler:
        for part in handler.group("names").split(","):
            key, _, alias = part.partition(":")
            key, alias = key.strip(), (alias or key).split("=")[0].strip()
            if key in _REQUEST_PARTS and re.fullmatch(r"[A-Za-z_$][\w$]*", alias):
                state.tainted[alias] = (number, f"req.{key}")
    append = _APPEND.match(line)
    if append:
        code = _without_literals(append.group("value"), language)
        source, used = language.sources.search(code), _mentions(code, set(state.tainted))
        if source or used:
            state.tainted[append.group("target")] = (number, source.group(0) if source else state.tainted[used][1])
            state.built.add(append.group("target"))                # StringBuilder.append(外部輸入):組出來的字串
        return True
    return False


def _propagate(number: int, line: str, state: _State, language: Language) -> None:
    _out_sources(number, line, state, language)
    if _special_forms(number, line, state, language):
        return
    if _MEMBER.match(line) or _FIELD.match(line):
        _propagate_fields(number, line, state, language)
        return
    match = language.assign.match(line)
    if not match:
        return
    targets = _names(match.group("name"), language)
    value = match.group("value")
    if language.sanitizers.search(value):
        for target in targets:
            state.tainted.pop(target, None)                                # 淨化過:不再算污染
        return
    code = _without_literals(value, language)                      # 字串裡剛好寫了 req.query 不算
    source = language.sources.search(code)
    used = _mentions(code, set(state.tainted))
    if source or used:
        origin = source.group(0) if source else state.tainted[used][1]
        built = _built(value, used, bool(source), language) or used in state.built \
            or bool(re.search(r"(?:\.|\+)=(?!=)", line.split(value, 1)[0]))     # $sql .= $_GET[...]:一段一段組出來的字串
        for target in targets:
            state.tainted[target] = (number, origin)
            (state.built.add if built else state.built.discard)(target)
    elif "+=" not in line:
        for target in targets:
            state.tainted.pop(target, None)                                # 重新指定成別的值
            state.built.discard(target)


def _built(value: str, used: str, sourced: bool, language: Language) -> bool:
    """這個運算式是不是把外部輸入組進字串(相加或插值)。"""
    if used and re.search(language.concat.format(v=re.escape(used)), value):
        return True
    return sourced and bool(re.search(r"""[`'"]\s*\+|\+\s*[`'"]|\$\{|\.\s*\$""", value))


_INTERPOLATION_MARKS = re.compile(r"^(?:\$\{?|#\{)|\}$")


def _without_literals(text: str, language: Language) -> str:
    """把字串的內容拿掉(保留引號),只留真的程式:字串裡剛好寫了 req.query 或變數名稱不算。
    會插入變數的字串留著裡面的運算式:JS 的 `…${x}…`、C# 的 $"…{x}…";PHP 的雙引號字串整段留著。"""
    out, index, size = [], 0, len(text)
    while index < size:
        ch = text[index]
        if ch not in "'\"`":
            out.append(ch)
            index += 1
            continue
        end = index + 1
        while end < size and text[end] != ch:
            end += 2 if text[end] == "\\" else 1
        body = text[index + 1:end]
        interpolated = ch == "`" or (ch == '"' and index > 0 and text[index - 1] == "$")
        if ch == '"' and language is PHP:
            kept = " ".join(re.findall(r"\{?\$\w+(?:\[[^\]]*\])?\}?", body))        # PHP 的 "…$x…" 會插入變數
        elif ch == '"' and language.interpolation:              # 只留插入的運算式本身:"…$name…" → name
            kept = " ".join(_INTERPOLATION_MARKS.sub(" ", item) for item in re.findall(language.interpolation, body))
        else:
            kept = " ".join(re.findall(r"\$?\{[^}]*\}", body)) if interpolated else ""
        out.append(ch + kept + ch)
        index = end + 1
    return "".join(out)


def _read_source(language: Language, code: str) -> re.Match | None:
    """讀外部輸入的地方;被指定(location.search = …)是寫進去,不是讀出來(第 27 代:真實專案的誤報)。"""
    for match in language.sources.finditer(code):
        if not re.match(r"\s*=(?!=)", code[match.end():]):
            return match
    return None


# 網址裡在主機名稱之後的「/」:外部輸入只出現在這之後,主機是固定的,改的只是路徑(第 27 代:真實專案的誤報)
_PATH_SLASH = re.compile(r"""['"`][^'"`]*?(?<![:/])/(?!/)|\}/""")


def _fixed_host(raw: str, direct: re.Match | None, name: str) -> bool:
    """對外連線的網址:外部輸入前面已經有固定的主機與路徑的「/」(BASE + '/api/' + id)。"""
    spots = [raw.find(direct.group(0))] if direct else []
    hit = re.search(rf"(?<![\w$.]){re.escape(name)}(?![\w$])", raw) if name else None
    spots += [hit.start()] if hit else []
    spots = [s for s in spots if s > 0]
    return bool(spots) and bool(_PATH_SLASH.search(raw[:min(spots)]))


def _first_argument(rest: str) -> str:
    """呼叫的第一個參數(到同一層的逗號或右括號為止);沒有括號時是整段(PHP 的反引號、echo)。"""
    start = rest.find("(")
    if start < 0:
        return rest
    depth, quote = 0, ""
    for index in range(start + 1, len(rest)):
        ch = rest[index]
        if quote:
            quote = "" if ch == quote and rest[index - 1] != "\\" else quote
        elif ch in "'\"`":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return rest[start + 1:index]
            depth -= 1
        elif ch == "," and depth == 0:
            return rest[start + 1:index]
    return rest[start + 1:]


def _unsafe_argument(rest: str, direct, name: str, state: _State, language: Language) -> bool:
    """SQL 與指令:外部輸入在第一個參數(查詢字串或指令本身)裡,或被組進字串,才算危險;
    只出現在後面的參數(參數化查詢的值、參數陣列)是安全的寫法。"""
    if name and name in state.built:
        return True                                    # 已經用外部輸入組好的字串(mysqli_query($conn, $sql) 的 $sql)
    first = _without_literals(_first_argument(rest), language)        # 字串裡的字不算變數(插值的部分照算)
    if re.match(r"\s*[a-z_]\w*:\s", first):
        first = ""                                     # Rails 的 where(name: params[:name]):雜湊條件,框架會跳脫
    if direct and language.sources.search(first):
        return True
    if name and _mentions(first, {name}):
        return True
    if name and re.search(language.concat.format(v=re.escape(name)), rest):
        return True
    return bool(direct) and bool(re.search(r"""[`'"]\s*\+|\+\s*[`'"]|\$\{|\.\s*\$""", rest))


def _sink(path: str, number: int, line: str, state: _State, language: Language) -> list[Finding]:
    out = []
    for kind, pattern in language.sinks:
        hit = pattern.search(line)
        if not hit:
            continue
        rest = line[hit.start():]
        if language.sanitizers.search(rest):
            continue
        code = _without_literals(rest, language)
        direct = _read_source(language, code)
        name = _mentions(code, set(state.tainted))
        if not (direct or name):
            continue
        if kind in NEEDS_CONCAT and not _unsafe_argument(rest, direct, name, state, language):
            continue                                                       # 只在後面的參數裡:參數化查詢、參數陣列
        if kind == "fmt" or kind == "ssrf" and language.url_first:         # 格式字串、網址:只看第一個參數
            raw = _first_argument("(" + line[hit.end():])
            fmt = _without_literals(raw, language)
            direct, name = _read_source(language, fmt), _mentions(fmt, set(state.tainted))
            if not (direct or name) or kind == "ssrf" and _fixed_host(raw, direct, name):
                continue
        origin = direct.group(0) if direct else f"第 {state.tainted[name][0]} 行的 {name}(來自 {state.tainted[name][1]})"
        rule, title, cwe, severity, risk, suggestion = KINDS[kind]
        out.append(Finding(rule_id=rule, source="taint-lite", category="security", severity=severity, title=title,
                           message=f"第 {number} 行:{origin} → 這裡。同一個檔案裡逐行追到的(JavaScript / TypeScript 另外追相對路徑的具名匯入),請確認中間有沒有檢查。",
                           risk=risk, suggestion=suggestion, cwe=cwe, file_path=path, line_start=number, line_end=number,
                           snippet=mask_secrets(line.strip()[:300])))
        break                                                              # 一行報一次就好
    return out
