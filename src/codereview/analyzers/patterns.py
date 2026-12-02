"""多語言的危險寫法樣式規則(內建,不需要安裝任何工具)。

逐行比對,只收「幾乎一定有問題」的寫法;跨行或間接的寫法抓不到,也可能誤報。
整行是註解的不檢查。規則代號是 PX-<主題>-<語言>,主題對應檢查項目總表裡的一項。
"""
from __future__ import annotations

import re

from codereview.ai.redact import mask_secrets
from codereview.models import Finding, Severity

JS = ("javascript", "typescript")
C_FAMILY = ("c", "cpp")
SCRIPT = ("shell", "powershell")     # 第 18 代第 2 輪:部署與維運的腳本;只套用腳本自己的規則
JVM = ("java", "kotlin", "scala")     # 第 18 代:Kotlin、Scala 用 Java 的函式庫,很多寫法一樣
CODE = ("python", "javascript", "typescript", "java", "csharp", "go", "c", "cpp", "php", "ruby", "kotlin", "swift", "rust",
        "scala", "dart", "lua", "perl", "groovy", "elixir")
NOT_PYTHON = tuple(lang for lang in CODE if lang != "python")      # Python 這幾類已由 Bandit 檢查

_SQL = r"(?i:SELECT\s[^\"'`]*\sFROM|INSERT\s+INTO|UPDATE\s[^\"'`]*\sSET|DELETE\s+FROM)"      # 大小寫都算

TOPICS = {
    "SQL": ("用字串組合 SQL", "security", "CWE-89",
            "查詢字串是用變數拼出來的。只要其中一個值來自使用者,對方就能改寫查詢,讀出或刪除資料(SQL 注入)。",
            "改用參數化查詢(prepared statement),把值當成參數傳入。"),
    "CMD": ("用字串組合系統指令", "security", "CWE-78",
            "指令是用變數拼出來的;值如果來自外部,對方可以夾帶其他指令在伺服器上執行。",
            "用參數陣列的方式啟動程式,不要經過 shell;或用白名單檢查輸入。"),
    "EVAL": ("動態執行程式碼或載入檔案", "security", "CWE-95",
             "把字串當成程式執行、或載入由外部決定的檔案,等於讓對方執行任意程式。",
             "不要對外部資料做動態執行;需要解析資料時用資料格式的解析器。"),
    "DESER": ("不安全的反序列化", "security", "CWE-502",
              "這種反序列化方式會依資料內容建立任意物件,資料來自外部時可以被用來執行程式。",
              "外部資料改用 JSON;必須用時限制可以還原的型別。"),
    "CRYPTO": ("弱雜湊或弱加密", "security", "CWE-327",
               "MD5、SHA-1、DES、RC4、ECB 模式都已經可以被實際破解,不能用來保護密碼或簽章。",
               "雜湊改用 SHA-256 以上;密碼用 bcrypt、scrypt 或 Argon2;加密用 AES-GCM。"),
    "TLS": ("關閉憑證驗證", "security", "CWE-295",
            "不驗證憑證時,連線可以被中間人攔截與竄改,HTTPS 形同虛設。",
            "保留預設的憑證驗證;內部憑證請把它加進信任清單,不要整個關掉。"),
    "MEM": ("不檢查長度的記憶體操作", "security", "CWE-120",
            "這個函式不檢查目的緩衝區的大小,輸入過長時會寫到緩衝區外面,造成當機或被用來執行程式。",
            "改用有長度限制的版本(fgets、strncpy、snprintf),或改用 std::string。"),
    "RAND": ("用一般亂數產生安全用途的值", "security", "CWE-338",
             "一般亂數可以被預測,拿來產生權杖、密碼或金鑰等於可以被猜到。",
             "改用密碼學等級的亂數來源(SecureRandom、crypto.randomBytes、crypto/rand)。"),
    "WEB": ("不安全的網頁設定或寫法", "security", "CWE-16",
            "這個設定會放寬瀏覽器或伺服器的保護,讓其他網站可以存取資料、或讓權杖更容易被偷走。",
            "只允許需要的來源;Cookie 加上 HttpOnly 與 Secure;權杖一定要驗證簽章。"),
    "DEBUG": ("除錯用的設定或程式留在程式碼裡", "maintainability", "CWE-489",
              "除錯模式與完整的錯誤訊息會把內部路徑、設定與堆疊洩漏給使用者。",
              "上線的設定關閉除錯模式;錯誤細節寫進日誌,不要回傳給使用者。"),
    "PERM": ("權限開太大或刪除範圍沒有保護", "security", "CWE-732",
             "所有人都能寫入的檔案可以被換成別的程式;刪除路徑用的變數是空的時候,會刪到上一層甚至整個磁碟。",
             "權限只給需要的人(例如 755、640);刪除前先確認變數有值(${VAR:?}),或用 set -u。"),
    "LOG": ("可能把敏感資料寫進日誌", "security", "CWE-532",
            "日誌通常保存很久、很多人看得到;密碼或權杖寫進去之後等於外洩。",
            "不要記錄密碼、權杖、卡號;需要追查時只記錄遮罩後的值。"),
}

# (主題, 語言, 嚴重度, 樣式)
_RULES: list[tuple[str, tuple[str, ...], Severity, str]] = [
    ("SQL", NOT_PYTHON, Severity.HIGH, rf"""["'`][^"'`]*\b{_SQL}\b[^"'`]*["'`]\s*(?:\+|\.)\s*[A-Za-z_$@]"""),
    # 字串裡直接插進變數。各語言的寫法不同,不能混在一起:
    #   ${x}、$x:JS/TS 的樣板字串、PHP、Kotlin、shell;MyBatis 的 ${} 也是危險的
    #   #{x}:只有 Ruby 是插值;在 Java 的 MyBatis 裡 #{} 是參數化查詢,是安全的寫法
    #   {x}:只有 C# 而且字串前面有 $ 才是插值;"... {0}" 只是格式字串
    ("SQL", NOT_PYTHON, Severity.HIGH, rf"""["`][^"`]*\b{_SQL}\b[^"`]*(?:\$\{{|\$[A-Za-z_]\w*)"""),
    ("SQL", ("ruby",), Severity.HIGH, rf"""["`][^"`]*\b{_SQL}\b[^"`]*#\{{"""),
    ("SQL", ("csharp",), Severity.HIGH, rf"""\$@?"[^"]*\b{_SQL}\b[^"]*\{{\w+\}}"""),
    ("SQL", NOT_PYTHON, Severity.HIGH, rf'''"[^"]*\b{_SQL}\b[^"]*"\s*\+\s*[A-Za-z_$@]'''),
    ("SQL", ("go", "c", "cpp"), Severity.HIGH, rf"""(?:Sprintf|sprintf|snprintf)\s*\([^)]*["`][^"`]*\b{_SQL}\b[^"`]*%[sdv]"""),
    # 第 18 代:Swift 的 \(x) 插值、Rust 的 format!、Scala 的 s"" 插值
    ("SQL", ("swift",), Severity.HIGH, rf'''"[^"]*\b{_SQL}\b[^"]*\\\('''),
    ("SQL", ("rust",), Severity.HIGH, rf'''format!\s*\(\s*"[^"]*\b{_SQL}\b[^"]*\{{'''),

    ("CMD", JVM, Severity.HIGH, r"""Runtime\.getRuntime\(\)\.exec\([^)]*\+"""),
    ("CMD", ("kotlin",), Severity.HIGH, r"""Runtime\.getRuntime\(\)\.exec\(\s*"[^"]*\$"""),
    ("CMD", ("scala",), Severity.HIGH, r"""\bs"[^"]*\$[^"]*"\s*\.\s*(?:!!?|lazyLines\b|run\b)|Process\(\s*s"[^"]*\$"""),
    ("CMD", ("rust",), Severity.MEDIUM, r"""Command::new\(\s*"(?:sh|bash|cmd(?:\.exe)?|powershell)"\s*\)\s*\.args?\(\s*\[?\s*"(?:-c|/c|/C)\""""),
    ("CMD", ("swift",), Severity.MEDIUM, r"""\.arguments\s*=\s*\[\s*"-c"\s*,\s*[^"\]\s]"""),
    ("CMD", ("csharp",), Severity.HIGH, r"""Process\.Start\([^)]*\+"""),
    ("CMD", ("go",), Severity.MEDIUM, r"""exec\.Command\(\s*"(?:sh|bash|cmd(?:\.exe)?|powershell)"\s*,\s*"(?:-c|/c|/C)"\s*,\s*[^")]"""),
    ("CMD", JS, Severity.HIGH, r"""\b(?:exec|execSync)\s*\(\s*(?:`[^`]*\$\{|[^)]*["'`]\s*\+)"""),
    ("CMD", ("php",), Severity.HIGH, r"""\b(?:system|exec|shell_exec|passthru|popen|proc_open)\s*\(\s*[^)]*\$"""),
    ("CMD", ("ruby",), Severity.HIGH, r"""(?:\b(?:system|exec)\s*\(?\s*["'][^"']*#\{|`[^`]*#\{|%x[\(\{\[][^\)\}\]]*#\{)"""),
    ("CMD", C_FAMILY, Severity.MEDIUM, r"""\b(?:system|popen)\s*\(\s*[^")\s]"""),

    ("EVAL", ("php",), Severity.HIGH, r"""\beval\s*\(|\bassert\s*\(\s*\$|\bcreate_function\s*\("""),
    ("EVAL", ("php",), Severity.CRITICAL, r"""\b(?:include|require)(?:_once)?\s*\(?\s*\$_(?:GET|POST|REQUEST|COOKIE)"""),
    ("EVAL", ("ruby",), Severity.HIGH, r"""\b(?:eval|instance_eval|class_eval)\s*[\(\s]\s*[^\s"'{]|\.(?:send|constantize)\(?\s*params"""),
    ("EVAL", ("java",), Severity.MEDIUM, r"""ScriptEngine\b.*\.eval\(|\.eval\(\s*[a-zA-Z_]\w*\s*\)\s*;.*ScriptEngine"""),
    ("EVAL", ("csharp",), Severity.MEDIUM, r"""CSharpScript\.(?:EvaluateAsync|RunAsync|Evaluate|Run)\("""),

    ("DESER", ("java",), Severity.HIGH, r"""new\s+(?:[\w.]+\.)?ObjectInputStream\s*\(|\bXMLDecoder\s*\("""),
    ("DESER", ("kotlin", "scala"), Severity.HIGH, r"""\b(?:ObjectInputStream|XMLDecoder)\s*\("""),
    ("DESER", ("swift",), Severity.HIGH, r"""NSKeyedUnarchiver\.unarchiveObject\(|\.requiresSecureCoding\s*=\s*false"""),
    ("DESER", ("csharp",), Severity.HIGH, r"""\b(?:BinaryFormatter|LosFormatter|NetDataContractSerializer|SoapFormatter)\b|TypeNameHandling\.(?:All|Auto|Objects|Arrays)"""),
    ("DESER", ("php",), Severity.HIGH, r"""\bunserialize\s*\(\s*\$"""),
    ("DESER", ("ruby",), Severity.HIGH, r"""\bMarshal\.load\b|\bYAML\.load\s*\("""),
    ("DESER", JS, Severity.HIGH, r"""require\(\s*['"]node-serialize['"]\s*\)|\.unserialize\s*\("""),

    ("CRYPTO", ("swift",), Severity.MEDIUM, r"""Insecure\.(?:MD5|SHA1)\b|\bCC_(?:MD5|SHA1)\s*\(|kCCAlgorithm(?:DES|3DES|RC4)\b|kCCOptionECBMode"""),
    ("CRYPTO", ("rust",), Severity.MEDIUM, r"""\bmd5::compute\s*\(|\b(?:Md5|Sha1)::(?:new|digest)\s*\(|\bdes::Des\b|\bRc4\b"""),
    ("CRYPTO", JVM, Severity.MEDIUM, r"""MessageDigest\.getInstance\(\s*"(?:MD5|SHA-?1)"|Cipher\.getInstance\(\s*"(?:DES|RC4|[^"]*ECB)"""),
    ("CRYPTO", ("csharp",), Severity.MEDIUM, r"""\b(?:MD5|SHA1)\.Create\s*\(|\b(?:MD5|SHA1|DES|RC2|TripleDES)CryptoServiceProvider\b|CipherMode\.ECB"""),
    ("CRYPTO", ("go",), Severity.MEDIUM, r"""\b(?:md5|sha1)\.(?:New|Sum)\b|\b(?:des|rc4)\.NewCipher\b"""),
    ("CRYPTO", JS, Severity.MEDIUM, r"""createHash\(\s*['"](?:md5|sha1)['"]|createCipher(?:iv)?\(\s*['"](?:des|rc4|[^'"]*ecb)"""),
    ("CRYPTO", ("php",), Severity.MEDIUM, r"""\b(?:md5|sha1)\s*\(\s*\$|\bmcrypt_\w+\s*\("""),
    ("CRYPTO", ("ruby",), Severity.MEDIUM, r"""Digest::(?:MD5|SHA1)\b|OpenSSL::Cipher(?:::Cipher)?\.new\(\s*['"](?:des|rc4)"""),
    ("CRYPTO", C_FAMILY, Severity.MEDIUM, r"""\b(?:MD5|SHA1)_(?:Init|Update|Final)\b|\bDES_(?:ecb|cbc|ncbc)_encrypt\b|\bEVP_(?:md5|sha1|des_\w+|rc4)\s*\("""),

    ("WEB", ("java",), Severity.MEDIUM, r"""csrf\(\s*\)\s*\.\s*disable\(\)|csrf\([^)]*(?:::disable|\.disable\(\))"""),
    ("WEB", ("python",), Severity.MEDIUM, r"""@csrf_exempt\b|WTF_CSRF_(?:ENABLED|CHECK_DEFAULT)\s*=\s*False"""),
    ("WEB", ("php", "ruby") + JS, Severity.MEDIUM, r"""skip_before_action\s+:verify_authenticity_token|protect_from_forgery\s+with:\s*:null_session|csrf\s*:\s*false|VerifyCsrfToken::class\s*\]\s*=>\s*false"""),
    ("TLS", JVM, Severity.HIGH, r"""ALLOW_ALL_HOSTNAME_VERIFIER|NoopHostnameVerifier|TrustAll\w*|setHostnameVerifier\(\s*\([^)]*\)\s*->\s*true"""),
    ("TLS", ("kotlin",), Severity.HIGH, r"""hostnameVerifier\s*(?:\{\s*_\s*,\s*_\s*->\s*true|=\s*HostnameVerifier\s*\{\s*_\s*,\s*_\s*->\s*true)"""),
    ("TLS", ("rust",), Severity.HIGH, r"""danger_accept_invalid_(?:certs|hostnames)\(\s*true\s*\)"""),
    ("TLS", ("swift",), Severity.HIGH, r"""completionHandler\(\s*\.useCredential\s*,\s*URLCredential\(\s*trust:|NSAllowsArbitraryLoads"""),
    ("TLS", ("csharp",), Severity.HIGH, r"""ServerCertificate(?:Custom)?ValidationCallback\s*\+?=\s*[^;]*(?:=>\s*true|return\s+true|DangerousAcceptAnyServerCertificateValidator)"""),
    ("TLS", ("go",), Severity.HIGH, r"""InsecureSkipVerify\s*:\s*true"""),
    ("TLS", JS, Severity.HIGH, r"""rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED['"\]\s]*=\s*['"]?0"""),
    ("TLS", ("php",) + C_FAMILY, Severity.HIGH, r"""CURLOPT_SSL_VERIFY(?:PEER|HOST)\s*,\s*(?:false|0|FALSE)\b"""),
    ("TLS", ("ruby",), Severity.HIGH, r"""OpenSSL::SSL::VERIFY_NONE|verify_ssl\s*[:=]>?\s*false"""),

    # 第 21 代:Elixir
    ("EVAL", ("elixir",), Severity.HIGH, r"""\bCode\.eval_(?:string|quoted|file)\s*\("""),
    ("EVAL", ("elixir",), Severity.MEDIUM, r"""\bString\.to_atom\s*\(\s*(?!["':])|\bList\.to_atom\s*\("""),
    ("SQL", ("elixir",), Severity.HIGH, rf"""\b(?:SQL\.query!?|Repo\.query!?|fragment)\s*\([^)]*"[^"]*(?:\b{_SQL}\b)?[^"]*#\{{"""),
    ("CMD", ("elixir",), Severity.HIGH, r"""\bSystem\.cmd\s*\(\s*"(?:sh|bash)"\s*,\s*\[\s*"-c"|:os\.cmd\s*\("""),
    ("DESER", ("elixir",), Severity.HIGH, r""":erlang\.binary_to_term\s*\((?![^)]*:safe)"""),
    ("WEB", ("elixir",), Severity.MEDIUM, r"""\braw\s*\(\s*@?\w+(?:\.\w+)*\s*\)|\braw\s+@[\w.]+|\bPhoenix\.HTML\.raw\s*\("""),
    # 第 21 代:Groovy 與 Jenkinsfile
    ("CMD", ("groovy",), Severity.HIGH, r"""\bsh\s*\(?\s*(?:script\s*:\s*)?"[^"]*\$\{?\s*(?:params|env\.(?:CHANGE_TITLE|CHANGE_BRANCH|BRANCH_NAME|CHANGE_AUTHOR\w*|GIT_\w+))"""),
    ("CMD", ("groovy",), Severity.HIGH, r"""\"[^\"]*\$\{?[A-Za-z_][^\"]*\"\s*\.execute\s*\(|\bRuntime\.getRuntime\(\)\.exec\s*\([^)]*\+"""),
    ("EVAL", ("groovy",), Severity.HIGH, r"""\bEval\.(?:me|x|xy|xyz)\s*\(|\bnew\s+GroovyShell\s*\([^)]*\)\s*\.evaluate\s*\(|\bevaluate\s*\(\s*(?!["'])[A-Za-z_]"""),
    ("LOG", ("groovy",), Severity.MEDIUM, r"""(?i)\becho\s+["'][^"']*\$\{?\s*(?:env\.)?\w*(?:password|passwd|secret|token|api_?key)\w*"""),
    ("WEB", ("groovy",), Severity.MEDIUM, r"""\burl\s*[=(]?\s*["']http://(?!localhost|127\.0\.0\.1)|\ballowInsecureProtocol\s*=?\s*true"""),
    # 第 21 代:Perl
    ("SQL", ("perl",), Severity.HIGH, rf"""->(?:prepare|do|selectall_\w+|selectrow_\w+|selectcol_\w+)\s*\(\s*(?:"[^"]*\b{_SQL}\b[^"]*\$|qq[{{(][^}})]*\b{_SQL}\b[^}})]*\$)"""),
    ("CMD", ("perl",), Severity.HIGH, r"""\b(?:system|exec)\s*\(?\s*"[^"]*\$|`[^`]*\$|\bqx\s*[{(\[/][^})\]/]*\$"""),
    ("CMD", ("perl",), Severity.HIGH, r"""\bopen\s*\(?\s*(?:my\s+)?\$?\w+\s*,\s*(?:"[^"<>|]*\$|\$\w+\s*\))"""),
    ("EVAL", ("perl",), Severity.HIGH, r"""\beval\s*\(?\s*\$|\bs/[^/]*/[^/]*/\w*e\w*"""),
    ("DESER", ("perl",), Severity.HIGH, r"""\b(?:Storable::)?(?:thaw|retrieve)\s*\(\s*\$|\bYAML(?:::Syck)?::Load\s*\("""),
    ("CRYPTO", ("perl",), Severity.MEDIUM, r"""\b(?:md5|md5_hex|sha1|sha1_hex)\s*\(|Digest::(?:MD5|SHA1)\b"""),
    ("TLS", ("perl",), Severity.HIGH, r"""\bverify_hostname\s*=>\s*0\b|SSL_verify_mode\s*=>\s*(?:0|SSL_VERIFY_NONE)\b"""),
    # 第 21 代:Lua(.. 是字串相加)
    ("SQL", ("lua",), Severity.HIGH, rf"""(?:"[^"]*\b{_SQL}\b[^"]*"|'[^']*\b{_SQL}\b[^']*')\s*\.\.\s*[A-Za-z_(]"""),
    ("CMD", ("lua",), Severity.HIGH, r"""\b(?:os\.execute|io\.popen)\s*\(\s*(?:[A-Za-z_][\w.]*\s*[,)]|["'][^"']*["']\s*\.\.)"""),
    ("EVAL", ("lua",), Severity.HIGH, r"""\b(?:loadstring|load|dofile|loadfile)\s*\(\s*(?!["'])[A-Za-z_]"""),
    ("RAND", ("lua",), Severity.MEDIUM, r"""(?i)(?=.*\b(?:token|passw|secret|nonce|salt|otp|session_?id|api_?key)\w*\b)(?=.*\bmath\.random\s*\()"""),
    ("TLS", ("lua",), Severity.HIGH, r"""\bssl_verify\s*=\s*false\b|\bverify\s*=\s*["']none["']"""),
    # 第 21 代:Dart(Flutter)
    ("SQL", ("dart",), Severity.HIGH, rf'''\.(?:rawQuery|rawInsert|rawUpdate|rawDelete|execute)\s*\(\s*["'][^"']*\b{_SQL}\b[^"']*\$'''),
    ("CMD", ("dart",), Severity.HIGH, r"""\bProcess\.(?:run|start|runSync)\s*\(\s*["'](?:sh|bash|cmd(?:\.exe)?|powershell)["']\s*,\s*\[\s*["'](?:-c|/c)["']"""),
    ("TLS", ("dart",), Severity.HIGH, r"""badCertificateCallback\s*=\s*\([^)]*\)\s*(?:=>\s*true|\{\s*return\s+true)"""),
    ("CRYPTO", ("dart",), Severity.MEDIUM, r"""\b(?:md5|sha1)\.convert\s*\("""),
    ("WEB", ("dart",), Severity.MEDIUM, r"""(?i)(?:SharedPreferences|prefs)\b.*\.setString\(\s*["'][^"']*(?:token|password|passwd|secret|jwt)"""),
    ("DEBUG", ("dart",), Severity.LOW, r"""^\s*debugPrint\s*\(.*(?:token|password|secret)"""),
    # 第 18 代第 2 輪:Shell 與 PowerShell 腳本
    ("EVAL", ("shell",), Severity.HIGH, r"""\b(?:curl|wget)\b[^|#]*\|\s*(?:sudo\s+(?:-\S+\s+)*)?(?:ba|z|da|k)?sh\b"""),
    ("EVAL", ("shell",), Severity.MEDIUM, r"""(?:^|[;&|]\s*)eval\s+["']?\$"""),
    ("EVAL", ("powershell",), Severity.HIGH, r"""(?i)\b(?:Invoke-Expression|iex)\b[^#\n]*(?:DownloadString|Invoke-WebRequest|iwr|irm|Invoke-RestMethod)|(?:DownloadString|Invoke-RestMethod|irm)\b[^#\n]*\|\s*(?:Invoke-Expression|iex)\b"""),
    ("EVAL", ("powershell",), Severity.MEDIUM, r"""(?i)\b(?:Invoke-Expression|iex)\s+(?:-Command\s+)?["(]?\$"""),
    ("TLS", ("shell",), Severity.HIGH, r"""\bcurl\b[^#\n]*\s(?:-k|--insecure)\b|\bwget\b[^#\n]*--no-check-certificate"""),
    ("TLS", ("powershell",), Severity.HIGH, r"""(?i)ServerCertificateValidationCallback\s*=\s*\{\s*\$true\s*\}|-SkipCertificateCheck\b"""),
    ("PERM", ("shell",), Severity.MEDIUM, r"""\bchmod\s+(?:-R\s+)?(?:0?777|a\+rwx|o\+w)\b"""),
    ("PERM", ("shell",), Severity.HIGH, r"""\brm\s+-(?:rf|fr|r)\s+["']?\$\{?[A-Za-z_]\w*\}?["']?/"""),
    ("PERM", ("powershell",), Severity.HIGH, r"""(?i)Remove-Item\s+["']?\$[A-Za-z_]\w*[\\/][^#\n]*-Recurse"""),
    ("MEM", C_FAMILY, Severity.HIGH, r"""\bgets\s*\("""),
    ("MEM", C_FAMILY, Severity.MEDIUM, r"""\b(?:strcpy|strcat|sprintf|vsprintf|wcscpy|wcscat)\s*\("""),
    ("MEM", C_FAMILY, Severity.MEDIUM, r"""\b(?:scanf|sscanf|fscanf)\s*\([^)]*"[^"]*%s"""),

    ("RAND", CODE, Severity.MEDIUM,
     r"""(?i)(?=.*\b(?:token|passw|secret|nonce|salt|otp|session_?id|api_?key)\w*\b)(?=.*(?:Math\.random\(|new\s+Random\(|\brand\(|\bmt_rand\(|\brand\.(?:Intn|Int|Read)\(|\bRandom\.(?:new|rand)\b|\bsrand\(|\brandom\.(?:random|randint|choice)\())"""),

    ("WEB", CODE, Severity.MEDIUM, r"""Access-Control-Allow-Origin["']?\s*[,:]\s*["']\*["']|\bAllowAnyOrigin\s*\(\s*\)|allowedOrigins\(\s*"\*"\s*\)|AllowAllOrigins\s*:\s*true"""),
    ("WEB", CODE, Severity.MEDIUM, r"""(?i)\bhttponly\s*[:=]\s*false|\bsetHttpOnly\(\s*false\s*\)|\bsecure\s*[:=]\s*false\s*[,}]"""),
    ("WEB", CODE, Severity.HIGH, r"""(?i)algorithms?\s*[:=]>?\s*\[?\s*["']none["']|ValidateIssuerSigningKey\s*=\s*false|RequireSignedTokens\s*=\s*false|verify_signature["']?\s*[:=]>?\s*false|\bjwt\.decode\([^)]*verify\s*=\s*False"""),
    ("WEB", JS, Severity.MEDIUM, r"""(?i)localStorage\.setItem\(\s*['"][^'"]*(?:token|jwt|passw|secret)"""),
    ("WEB", JS, Severity.LOW, r"""target=["']_blank["'](?![^>]*\brel=)"""),
    ("WEB", JS, Severity.MEDIUM, r"""\.postMessage\([^)]*,\s*['"]\*['"]\s*\)"""),
    ("WEB", ("php",), Severity.HIGH, r"""\b(?:echo|print)\s+[^;]*\$_(?:GET|POST|REQUEST|COOKIE)\["""),

    ("DEBUG", ("php",), Severity.LOW, r"""(?i)ini_set\(\s*['"]display_errors['"]\s*,\s*['"]?(?:1|on|true)"""),
    ("DEBUG", ("ruby",), Severity.LOW, r"""consider_all_requests_local\s*=\s*true"""),
    ("DEBUG", JVM, Severity.LOW, r"""\.printStackTrace\(\s*\)"""),
    ("DEBUG", ("go",), Severity.LOW, r"""gin\.SetMode\(\s*gin\.DebugMode\s*\)"""),
    ("DEBUG", JS, Severity.LOW, r"""^\s*debugger\s*;?\s*$"""),

    ("LOG", CODE, Severity.MEDIUM,
     r"""(?i)\b(?:log(?:ger|ging)?|console|fmt|System\.out|System\.err|Console|Debug|Trace|error_log|puts|printf?|println|NSLog|Rails\.logger)\b[\w.]*\s*[\(\s].*[,+(\s{$#]\s*\$?\{?\b(?:password|passwd|pwd|secret|token|api_?key|credit_?card|card_?number|ssn)\w*\b(?!\s*["'])"""),
]
_COMPILED = [(topic, languages, severity, re.compile(pattern)) for topic, languages, severity, pattern in _RULES]
# 區塊註解的延續行是「* 說明」或「*/」;*dst = …、*p = system(cmd) 是 C 的指標;--i 是遞減,-- 註解後面接空白
_COMMENT = re.compile(r"^\s*(?://|#(?!include|define|if|pragma)|\*(?:\s|/|$)|/\*|--(?:\s|$)|<!--)")
_CLOSED_BLOCK = re.compile(r"/\*.*?\*/")


def _code_part(line: str) -> str:
    """一行裡真正的程式:拿掉同一行就結束的區塊註解;以註解的延續或結尾(* …*/、*/)開頭的,只留 */ 後面的部分。"""
    stripped = line.lstrip()
    if stripped.startswith("*") and "*/" in stripped:
        line = stripped.split("*/", 1)[1]
    return _CLOSED_BLOCK.sub(" ", line) if "/*" in line else line


_PS_BLOCK = re.compile(r"<#.*?#>", re.S)
_SAFE_LOG = re.compile(r"(?i)redact|mask|\*\*\*|sanitiz|hash")
LANGUAGE_CODES = {"python": "PY", "javascript": "JS", "typescript": "TS", "java": "JAVA", "csharp": "CS", "go": "GO",
                  "c": "C", "cpp": "CPP", "php": "PHP", "ruby": "RB",
                  "kotlin": "KT", "swift": "SWIFT", "rust": "RS", "scala": "SCALA", "shell": "SH", "powershell": "PS", "elixir": "EX", "groovy": "GROOVY", "perl": "PL", "lua": "LUA", "dart": "DART"}


def languages_for(topic: str) -> tuple[str, ...]:
    seen: list[str] = []
    for rule_topic, languages, _severity, _pattern in _RULES:
        if rule_topic == topic:
            seen += [lang for lang in languages if lang not in seen]
    return tuple(seen)


def pattern_findings(path: str, text: str, language: str) -> list[Finding]:
    if language not in LANGUAGE_CODES:
        return []
    rules = [(topic, severity, pattern) for topic, languages, severity, pattern in _COMPILED if language in languages]
    if language == "powershell":
        text = _PS_BLOCK.sub(lambda m: "\n" * m.group(0).count("\n"), text)    # <# … #> 的區塊註解換成空行,行號不變
    findings, reported = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if language != "python":
            line = _code_part(line)                  # /* copy */ strcpy(dst, src);、*/ system(cmd); 後面是程式
        if len(line) > 600 or (_COMMENT.match(line) and language != "python" or
                               language == "python" and line.lstrip().startswith("#")) or not line.strip():
            continue
        for topic, severity, pattern in rules:
            if (number, topic) in reported or not pattern.search(line):
                continue
            if topic == "LOG" and _SAFE_LOG.search(line):
                continue
            reported.add((number, topic))
            title, category, cwe, risk, suggestion = TOPICS[topic]
            findings.append(Finding(
                rule_id=f"PX-{topic}-{LANGUAGE_CODES[language]}", source="patterns", category=category,
                severity=severity, title=title, message=f"第 {number} 行符合「{title}」的寫法(樣式比對,請確認是否真的有問題)。",
                risk=risk, suggestion=suggestion, cwe=cwe, file_path=path, line_start=number, line_end=number,
                snippet=mask_secrets(line.strip()[:300])))
    return findings
