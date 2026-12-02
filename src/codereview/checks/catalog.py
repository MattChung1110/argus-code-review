"""檢查項目總表:這個工具會檢查的每一件事,以及每一項在某次檢測裡的狀態。

狀態:
  found    已執行,發現問題(附數量)
  clean    已執行,沒有發現問題
  na       不適用(專案裡沒有這種檔案或設定),附原因
  notrun   沒有執行(工具沒安裝、檢測方式不包含、離線),附原因與怎麼啟用
  failed   工具執行失敗
"""
from __future__ import annotations

import functools
import importlib.util
import os
import shutil
import time
from dataclasses import dataclass

from codereview.analyzers import patterns

LANGUAGE_NAMES = {"python": "Python", "javascript": "JavaScript", "typescript": "TypeScript", "java": "Java",
                  "csharp": "C#", "go": "Go", "sql": "SQL", "c": "C", "cpp": "C++", "php": "PHP", "ruby": "Ruby",
                  "dockerfile": "Dockerfile", "yaml": "YAML", "terraform": "Terraform", "env": ".env", "qml": "QML",
                  "kotlin": "Kotlin", "swift": "Swift", "rust": "Rust", "scala": "Scala", "shell": "Shell",
                  "powershell": "PowerShell", "notebook": "Jupyter notebook", "elixir": "Elixir", "groovy": "Groovy", "perl": "Perl", "lua": "Lua", "dart": "Dart",
                  "vue": "Vue", "svelte": "Svelte", "html": "HTML", "manifest": "AndroidManifest.xml",
                  "plist": "Info.plist", "properties": ".properties", "nginx": "Nginx", "apache": "Apache", "bicep": "Bicep"}
ALL_CODE = ("python", "javascript", "typescript", "java", "csharp", "go", "c", "cpp", "php", "ruby", "kotlin", "swift", "rust", "scala", "dart", "lua", "perl", "groovy", "elixir")
JS = ("javascript", "typescript")
MODE_RANK = {"quick": 0, "dynamic": 1, "standard": 2, "deep": 3, "full": 4}
MODE_NAMES = {"quick": "快速", "dynamic": "實測", "standard": "標準", "deep": "深度", "full": "完整"}


@dataclass(frozen=True)
class Check:
    id: str
    group: str
    name: str
    what: str
    tool: str                      # 對應 scan 的 tools 鍵
    languages: tuple[str, ...]     # 空的表示不看語言
    rules: tuple[str, ...] = ()    # 問題的規則代號(前綴比對);空的表示這一項不直接產生問題
    source: str = ""               # 限定問題來源(Ruff 與 Bandit 的代號都以 B 開頭,要靠來源區分)
    mode: str = "quick"            # 最低需要的檢測方式
    needs: str = ""                # 其他前提:requirements / package-lock / tables / git


def _c(id, group, name, what, tool, languages, rules=(), source="", mode="quick", needs=""):
    return Check(id, group, name, what, tool, tuple(languages), tuple(rules), source, mode, needs)


PY = ("python",)
FLOW_LITE = ("javascript", "typescript", "php", "java", "go", "csharp", "ruby", "kotlin", "rust", "c", "cpp", "scala", "swift")     # 第 19 代:Python 以外的資料流(dataflow/taint_lite.py)
CATALOG: list[Check] = [
    # ---- 正確性 ----
    _c("syntax", "正確性", "語法錯誤", "檔案無法解析或執行就會失敗的語法問題。", "ruff", PY, ("E9", "PARSE001")),
    _c("undefined", "正確性", "使用未定義的名稱", "用到沒有定義或拼錯的變數、函式。", "ruff", PY, ("F821", "F822", "F823"), "ruff"),
    _c("unused", "正確性", "沒用到的匯入與變數", "匯入後沒使用、指派後沒使用、重複定義。", "ruff", PY, ("F401", "F841", "F811", "F842"), "ruff"),
    _c("pyflakes", "正確性", "其他常見錯誤", "格式字串參數不符、比較寫法錯誤、return 或 yield 放錯位置等。", "ruff", PY, ("F",), "ruff"),
    _c("bugbear", "正確性", "容易出錯的寫法", "可變的預設參數、迴圈裡的閉包、無用的運算式等。", "ruff", PY, ("B",), "ruff"),
    _c("pylint", "正確性", "Pylint 的錯誤與警告", "無效的字元、錯誤的呼叫方式、可疑的全域變數用法等。", "ruff", PY, ("PLE", "PLW"), "ruff"),
    # ---- 錯誤處理 ----
    _c("resource", "正確性", "檔案開了沒有關", "open() 沒有用 with,也沒有在所有路徑上關閉。", "ruff", PY, ("SIM115",), "ruff"),
    _c("datetime", "正確性", "沒有時區的時間", "datetime.now()、utcnow() 沒有帶時區,跨時區或存進資料庫時會差幾個小時。", "ruff", PY, ("DTZ",), "ruff"),
    _c("async", "正確性", "async 函式裡的陷阱", "在 async 函式裡呼叫會卡住的函式;建立背景工作卻沒有留著它。", "ruff", PY, ("ASYNC", "RUF006"), "ruff"),
    _c("compare", "正確性", "比較的寫法錯了", "和 None、True、型別比較時用了 ==。", "ruff", PY, ("E711", "E712", "E721"), "ruff"),
    _c("mass-assign", "資安寫法", "把整包請求資料展開成物件的欄位", "用 ** 把使用者送來的每個欄位都交給建構子或更新函式(CWE-915)。", "deep", PY, ("MASS001",)),
    _c("idor", "資安寫法", "用網址裡的編號取資料,沒有確認是誰的", "路由有登入檢查,但函式裡沒有提到目前的使用者或擁有者(CWE-639;推測)。", "deep", PY, ("AUTH003",)),
    _c("open-redirect", "資料流", "外部輸入當成轉址的目的地", "追蹤外部輸入流到 redirect()(CWE-601)。", "taint", PY, ("TAINT-REDIRECT",), "taint"),
    _c("layering", "架構", "底層匯入上層", "依資料夾名稱推測分層(介面、商業邏輯、資料),底層的檔案匯入了上層的(推測)。", "deep", PY, ("ARCH003",)),
    _c("license", "相依套件", "傳染性授權的套件", "宣告的套件是 GPL、AGPL 這類授權(只查這台電腦上有安裝的)。", "supply", PY, ("LIC001",), needs="requirements"),
    _c("dev-dep", "相依套件", "正式的程式匯入了開發用的套件", "套件只宣告在開發用的清單,卻被不是測試的程式匯入。", "supply", PY, ("DEP004",), needs="requirements"),
    _c("custom", "程式碼衛生", "專案自己定義的規則", "在專案設定裡用正規表示式定義的規則。", "deep", (), ("CUSTOM-",)),
    _c("suppress", "程式碼衛生", "略過問題的註解", "略過的註解沒有寫規則或理由(不會生效);略過了卻沒有對應的問題。", "deep", (), ("SUP",)),
    _c("upload", "資安寫法", "上傳的檔案用原本的檔名直接存", "沒有經過 secure_filename(),也沒有檢查副檔名(CWE-434)。", "deep", PY, ("UPL001",)),
    _c("redos", "資安寫法", "會卡死的正規表示式", "括號裡外都有不限次數的重複,例如 (a+)+(CWE-1333)。", "deep", PY, ("REDOS001",)),
    _c("missing-auth", "資安寫法", "路由沒有身分檢查", "會改資料的路由找不到身分或權限的檢查,而專案裡別的路由有(CWE-862;推測)。", "deep", PY, ("AUTH",)),
    _c("check-then-act", "正確性", "先檢查再更新,中間沒有鎖", "檢查一個欄位之後用它現在的值算出新值存回去,函式裡沒有鎖或交易(CWE-362;推測)。", "deep", PY, ("RACE002",)),
    _c("gha-supply", "資安寫法", "GitHub Actions 的供應鏈", "第三方 action 只用標籤固定;流程沒有宣告權限。", "deep", (), ("CFG-GHA-TAG", "CFG-GHA-NOPERM")),
    _c("logic", "正確性", "看得出來會出錯的邏輯", "索引超出範圍、互相矛盾的條件、除以長度之前沒有檢查是不是空的、用系統時間相減來量時間長度。", "logic", PY, ("LGC",)),
    _c("unreachable", "正確性", "永遠執行不到的程式", "return、raise、continue、break 後面同一層還有程式。", "deep", PY, ("DEAD002",)),
    _c("fail-open", "錯誤處理", "檢查函式在出錯時放行", "做檢查的函式在攔到例外時回傳 True(OWASP 2025 A10)。", "deep", PY, ("EXC001",)),
    _c("error-leak", "錯誤處理", "把錯誤的細節回給使用者", "路由在出錯時把例外的內容放進回應(CWE-209)。", "deep", PY, ("EXC002",)),
    _c("bare-except", "錯誤處理", "裸 except", "except 沒有指定例外類型,連 Ctrl+C 都會被攔下。", "ruff", PY, ("E722",), "ruff"),
    _c("blind-except", "錯誤處理", "攔截所有例外", "用 except Exception 把所有錯誤一起接住。", "ruff", PY, ("BLE",), "ruff"),
    _c("swallow", "錯誤處理", "例外被吞掉", "接住例外後只寫 pass 或 continue,出錯時沒有任何痕跡。", "bandit", PY, ("B110", "B112"), "bandit"),
    # ---- 資安寫法 ----
    _c("sqli", "資安寫法", "用字串組合 SQL", "以 %、+ 或 f-string 組出 SQL 字串。", "bandit", PY, ("B608", "B610", "B611"), "bandit"),
    _c("shell", "資安寫法", "呼叫系統指令的方式", "shell=True、os.system、用部分路徑啟動程式等。", "bandit", PY,
       ("B601", "B602", "B603", "B604", "B605", "B606", "B607", "B609"), "bandit"),
    _c("exec", "資安寫法", "eval 與 exec", "把字串當成程式碼執行。", "bandit", PY, ("B102", "B307"), "bandit"),
    _c("deserialize", "資安寫法", "不安全的反序列化", "pickle、marshal、yaml.load、torch.load 載入不可信的資料。", "bandit", PY,
       ("B301", "B302", "B506", "B614"), "bandit"),
    _c("crypto", "資安寫法", "弱雜湊與弱加密", "MD5、SHA1、過短的金鑰、已淘汰的加密演算法。", "bandit", PY,
       ("B303", "B304", "B305", "B324", "B505"), "bandit"),
    _c("tls", "資安寫法", "憑證與 TLS 設定", "關閉憑證驗證、使用舊版 SSL/TLS、SSH 不驗證主機。", "bandit", PY,
       ("B501", "B502", "B503", "B504", "B323", "B507"), "bandit"),
    _c("random", "資安寫法", "用一般亂數做安全用途", "用 random 產生權杖、密碼或金鑰。", "bandit", PY, ("B311",), "bandit"),
    _c("hardcoded-bandit", "資安寫法", "寫死的密碼(參數與預設值)", "函式參數、預設值或字串裡的密碼。", "bandit", PY,
       ("B105", "B106", "B107"), "bandit"),
    _c("tempfile", "資安寫法", "不安全的暫存檔", "寫死的 /tmp 路徑、mktemp。", "bandit", PY, ("B108", "B306"), "bandit"),
    _c("debug", "資安寫法", "除錯模式與對外綁定", "Flask debug=True、服務綁定 0.0.0.0。", "bandit", PY, ("B201", "B104"), "bandit"),
    _c("xml", "資安寫法", "XML 解析", "會被 XML 外部實體攻擊的解析方式。", "bandit", PY,
       ("B313", "B314", "B315", "B316", "B317", "B318", "B319", "B320", "B405", "B406", "B407", "B408", "B409",
        "B410", "B411"), "bandit"),
    _c("network", "資安寫法", "網路連線", "沒有設定逾時、使用 FTP 或 Telnet 等明文協定、開啟任意網址。", "bandit", PY,
       ("B113", "B310", "B312", "B321", "B401", "B402"), "bandit"),
    _c("template", "資安寫法", "樣板沒有自動跳脫", "Jinja2 關閉 autoescape、Mako、Django mark_safe。", "bandit", PY,
       ("B701", "B702", "B703"), "bandit"),
    _c("assert", "資安寫法", "用 assert 做檢查", "assert 在最佳化模式下會被移除,不能拿來做權限或輸入檢查。", "bandit", PY, ("B101",), "bandit"),
    _c("bandit-other", "資安寫法", "其他 Bandit 規則", "檔案權限過寬、危險模組的匯入等。", "bandit", PY, ("B",), "bandit"),
    # ---- 密碼與金鑰 ----
    _c("secret-assign", "密碼與金鑰", "寫死的密碼或金鑰", "password、token、api_key 等變數直接寫了值。", "secrets", (), ("SEC001",)),
    _c("secret-aws", "密碼與金鑰", "AWS 存取金鑰", "AKIA 開頭的金鑰。", "secrets", (), ("SEC002",)),
    _c("secret-private", "密碼與金鑰", "私密金鑰", "PEM 格式的私密金鑰內容。", "secrets", (), ("SEC003",)),
    _c("secret-history", "密碼與金鑰", "git 歷史裡刪掉的金鑰", "最近 500 個提交加進來、現在的檔案裡已經沒有的金鑰。", "secrets", (),
       ("SEC-HIST",)),
    _c("cred-files", "密碼與金鑰", "放在專案裡的憑證檔",
       "私鑰與憑證庫(.pem、id_rsa、.p12…)、.npmrc / .pypirc / .netrc / .git-credentials / .docker/config.json / kubeconfig 裡的帳密與權杖、.htpasswd。",
       "secrets", (), ("CRED0",)),
    _c("secret-api", "密碼與金鑰", "服務的 API 金鑰", "Anthropic、OpenAI、GitHub、GitLab、Slack、Google、Stripe、SendGrid、npm、PyPI、Hugging Face、Azure 儲存體、Telegram、Shopify、DigitalOcean 等格式的金鑰。", "secrets", (), ("SEC004",)),
    _c("secret-url", "密碼與金鑰", "連線字串裡的密碼", "資料庫或服務的網址裡帶著帳號密碼。", "secrets", (), ("SEC005",)),
    _c("ai-injection", "資安寫法", "想操縱 AI 的文字(提示注入)",
       "註解或字串裡有要 AI 不理會原本規則、回傳空的結果、把問題標成低的句子(英文與中文的明確句型)。",
       "injection", (), ("AI-INJ001",)),
    _c("gitleaks", "密碼與金鑰", "gitleaks 規則庫", "一百多種服務的金鑰格式。", "gitleaks", (), ("GL-",)),
    # ---- 資料流 ----
    _c("flow-lite", "資料流", "其他語言的資料流",
       "外部輸入(req.query、$_GET、@RequestParam…)流到 SQL、指令、eval、網頁輸出、檔案路徑、連線網址、轉址;逐行追,"
       "JavaScript / TypeScript、Go、Java、Kotlin、C#、PHP 也追到其他檔案的函式(最多經過三層檔案)。",
       "taint", FLOW_LITE, ("TAINT-",)),
    _c("taint-sql", "資料流", "外部輸入流到 SQL", "網頁請求或使用者輸入沒有驗證就組進查詢。", "taint", PY, ("TAINT-SQL",)),
    _c("taint-cmd", "資料流", "外部輸入流到系統指令", "外部輸入沒有驗證就當成指令執行。", "taint", PY, ("TAINT-CMD",)),
    _c("taint-eval", "資料流", "外部輸入被當成程式執行", "外部輸入傳進 eval 或 exec。", "taint", PY, ("TAINT-EVAL",)),
    _c("taint-path", "資料流", "外部輸入當成檔案路徑", "可以用 ../ 讀寫預期以外的檔案。", "taint", PY, ("TAINT-PATH",)),
    _c("taint-deser", "資料流", "外部輸入被反序列化", "外部資料傳進 pickle 或不安全的 YAML 載入。", "taint", PY, ("TAINT-DESER",)),
    _c("taint-xss", "資料流", "外部輸入組進 HTML", "外部輸入直接組進樣板字串。", "taint", PY, ("TAINT-XSS",)),
    _c("taint-ssrf", "資料流", "外部輸入當成連線網址", "讓伺服器去連對方指定的位址。", "taint", PY, ("TAINT-SSRF",)),
    _c("insecure-default", "資安寫法", "不安全的預設值",
       "沒有設定時用寫死的金鑰、除錯預設開、驗證預設關、安全參數預設 False、空的金鑰也通過(第 3 代,參考 Trail of Bits)。",
       "logic", ("python", "javascript", "typescript"), ("DEF001", "DEF002", "DEF003", "DEF004"), "logic"),
    _c("own-guard", "資料流", "沒有用專案自己的安全函式",
       "專案自己有檢查或清理輸入的函式,別處同一類危險操作都先用它,這裡卻沒有(第 2 代,參考 Anthropic security-review)。",
       "logic", ("python", "javascript", "typescript"), ("GUARD001",), "logic"),
    # ---- 資料庫 ----
    _c("db-pk", "資料庫", "資料表沒有主鍵", "從 .sql 與 ORM 模型找出沒有主鍵的表。", "dbschema", ("python", "sql"), ("DB001",), needs="tables"),
    _c("db-fk-index", "資料庫", "外鍵沒有索引", "外鍵欄位沒有索引,JOIN 與刪除會掃整張表。", "dbschema", ("python", "sql"), ("DB002",), needs="tables"),
    _c("db-unknown", "資料庫", "用到沒有定義的資料表", "SQL 裡的表名在專案的定義裡找不到。", "dbschema", PY, ("DB003",), needs="tables"),
    _c("db-select-star", "資料庫", "SELECT *", "查詢沒有列出需要的欄位。", "dbschema", PY, ("DB004",)),
    _c("db-where", "資料庫", "程式裡沒有 WHERE 的 UPDATE 與 DELETE", "execute() 裡的敘述會影響整張資料表。", "dbschema", PY, ("DB008",)),
    _c("db-loop", "資料庫", "迴圈裡查詢資料庫", "每跑一圈查一次(N+1 查詢)。", "dbschema", PY, ("DB005",)),
    # ---- 架構 ----
    _c("cycle", "架構", "模組循環依賴", "模組互相匯入形成循環。", "graph", ALL_CODE, ("ARCH001",)),
    # ---- 可維護性 ----
    _c("cognitive", "可維護性", "函式很難讀懂", "認知複雜度超過 30:每個 if、迴圈、except 加 1,包在越多層裡加越多。", "deep", PY, ("CPX001",)),
    _c("params", "可維護性", "參數太多", "一個函式超過 7 個參數。", "deep", PY, ("CPX002",)),
    _c("nesting", "可維護性", "巢狀太深", "if、迴圈、try 包了超過 5 層。", "deep", PY, ("CPX003",)),
    _c("dead-code", "可維護性", "沒人用的函式與類別", "整個專案找不到任何地方提到它的名字(推測,要人確認)。", "deep", PY, ("DEAD001",)),
    _c("assertless", "可維護性", "測試裡沒有任何檢查", "測試函式沒有 assert,也沒有預期例外的寫法。", "deep", PY, ("TST001",)),
    _c("complexity", "可維護性", "函式太複雜", "循環複雜度超過 10(提醒)或 20(警告)。", "radon", PY, ("CPLX",)),
    _c("long-function", "可維護性", "函式太長", "單一函式超過 80 行。", "size", PY, ("LEN001",)),
    _c("large-file", "可維護性", "檔案太大", "單一檔案超過 800 行。", "size", PY, ("LEN002",)),
    # ---- 相依套件 ----
    _c("pip-audit", "相依套件", "Python 套件的已知漏洞", "比對 requirements.txt 與公開的漏洞資料庫。", "pip-audit", PY, ("DEP-",), needs="requirements"),
    _c("undeclared", "相依套件", "匯入了沒有宣告的套件", "程式匯入的套件不在 requirements.txt 或 pyproject.toml 裡。", "supply", PY, ("DEP001",), needs="requirements"),
    _c("unused-dep", "相依套件", "宣告了卻沒有用到的套件", "宣告的套件沒有任何程式匯入(推測,外掛類的要人確認)。", "supply", PY, ("DEP002",), needs="requirements"),
    _c("unpinned", "相依套件", "套件沒有鎖定版本", "requirements.txt 裡沒有用 == 指定版本的套件。", "deps", PY, ("REQ001",), needs="requirements"),
    _c("argus-config", "相依套件", ".argus.toml 關掉或調低了資安規則", "專案裡的 .argus.toml 停用了資安相關的規則,或把它們調成中、低;一條一個提醒,列出理由。", "config", (), ("ARG001",)),
    _c("pkg-lock", "相依套件", "套件沒有鎖定檔", "package.json、Cargo.toml、Gemfile、composer.json、go.mod、pubspec.yaml、Pipfile、mix.exs 旁邊沒有鎖定檔。", "deps", (), ("PKG001",)),
    _c("pkg-source", "相依套件", "套件從不安全或額外的來源安裝", "--extra-index-url(依賴混淆)、http 或 git:// 的套件庫、不驗證憑證(--trusted-host、strict-ssl=false、secure-http: false)。", "deps", (), ("PKG002",)),
    _c("pkg-any", "相依套件", "套件的版本是 * 或 latest", "package.json、composer.json、Cargo.toml、pubspec.yaml 裡寫成 *、latest、any、dev-master 的套件。", "deps", (), ("PKG003",)),
    _c("pkg-hook", "相依套件", "安裝時執行的指令下載或執行外部的東西", "npm 的 preinstall / install / postinstall / prepare、Composer 的 post-install-cmd 裡有 curl、wget、網址、node -e、sh -c、eval。", "deps", (), ("PKG004",)),
    _c("pkg-bad", "相依套件", "鎖定了已知被入侵的版本", "package-lock.json、yarn.lock、Gemfile.lock、Cargo.lock、requirements 的 == 裡有公開事件中被植入惡意程式的版本(event-stream 3.3.6、ua-parser-js 0.7.29、rest-client 1.6.13…)。", "deps", (), ("PKG005",)),
    _c("npm-audit", "相依套件", "npm 套件的已知漏洞", "對 package-lock.json 執行 npm audit。", "npm-audit", JS, ("NPM-",), needs="package-lock"),
    # ---- JavaScript / TypeScript ----
    _c("js-eval", "JavaScript 與 TypeScript", "eval 與 new Function", "把字串當成程式碼執行。", "jsbasic", JS, ("JS001",)),
    _c("js-html", "JavaScript 與 TypeScript", "直接寫入 innerHTML", "innerHTML、outerHTML、dangerouslySetInnerHTML。", "jsbasic", JS, ("JS002",)),
    _c("js-write", "JavaScript 與 TypeScript", "document.write", "把字串直接當成 HTML 寫進頁面。", "jsbasic", JS, ("JS003",)),
    _c("eslint", "JavaScript 與 TypeScript", "ESLint", "用專案自己的 ESLint 設定檢查錯誤與壞味道。", "eslint", JS, ("ES-",)),
    # ---- 各語言的危險寫法(樣式比對) ----
    *[_c(f"px-{topic.lower()}", "各語言的危險寫法", name, what, "patterns", patterns.languages_for(topic), (f"PX-{topic}-",))
      for topic, name, what in [
          ("SQL", "用字串組合 SQL", "查詢字串用變數相加或內插組成。"),
          ("CMD", "用字串組合系統指令", "exec、system、Process.Start 等的指令是拼出來的。"),
          ("EVAL", "動態執行程式碼或載入檔案", "eval、動態 include、instance_eval 等。"),
          ("DESER", "不安全的反序列化", "ObjectInputStream、BinaryFormatter、unserialize、Marshal.load 等。"),
          ("CRYPTO", "弱雜湊與弱加密", "MD5、SHA-1、DES、RC4、ECB 模式。"),
          ("TLS", "關閉憑證驗證", "InsecureSkipVerify、rejectUnauthorized: false、VERIFY_NONE 等。"),
          ("MEM", "不檢查長度的記憶體操作", "gets、strcpy、strcat、sprintf、scanf(\"%s\")。"),
          ("RAND", "用一般亂數產生權杖或密碼", "Math.random、rand()、new Random() 用在安全用途。"),
          ("WEB", "不安全的網頁設定", "CORS 開放所有來源、關閉 CSRF 保護、Cookie 沒有 HttpOnly、JWT 不驗簽、權杖放進 localStorage。"),
          ("DEBUG", "除錯設定留在程式碼裡", "display_errors、printStackTrace、debugger 等。"),
          ("LOG", "敏感資料寫進日誌", "把 password、token、api_key 等變數寫進日誌或印出來。"),
          ("PERM", "權限開太大或刪除範圍沒有保護", "chmod 777、變數是空的時候會變成 rm -rf /(Shell 與 PowerShell 腳本)。"),
      ]],
    # ---- Jupyter notebook(第 18 代) ----
    _c("notebook", "各語言的危險寫法", "Jupyter notebook 的程式格", "eval、exec、pickle 與 torch.load、shell 指令、verify=False、yaml.load。",
       "patterns", ("notebook",), ("NB0",)),
    _c("ui-template", "各語言的危險寫法", "畫面樣板(Vue、Svelte、HTML)",
       "v-html、{@html}、|safe 這類不跳脫的插入,外部 script 沒有 integrity,表單送到 http://;<script> 裡的程式套用 JavaScript 規則。",
       "patterns", ("vue", "svelte", "html"), ("TPL0",)),
    # ---- 容器與部署設定 ----
    _c("cfg-docker", "容器與部署設定", "Dockerfile", "以 root 執行、基底映像檔沒有版本、下載指令稿直接執行、密碼寫在 ENV、把密碼檔複製進映像檔。", "config", (), ("CFG-DOCKER-",), needs="dockerfile"),
    _c("cfg-compose", "容器與部署設定", "Docker Compose", "特權模式、掛載 Docker socket、使用主機網路、資料庫的連接埠對外開放、密碼直接寫在檔案裡。", "config", (), ("CFG-COMPOSE-",), needs="compose"),
    _c("cfg-k8s", "容器與部署設定", "Kubernetes", "特權容器、以 root 執行、共用節點網路、沒有資源上限、映像檔沒有版本、掛載節點的資料夾、密碼直接寫在環境變數。", "config", (), ("CFG-K8S-",), needs="kubernetes"),
    _c("cfg-gha", "容器與部署設定", "GitHub Actions", "沒有鎖定版本的 action、把 PR 內容放進指令、權限過大、pull_request_target。", "config", (), ("CFG-GHA-",), needs="actions"),
    _c("cfg-tf", "容器與部署設定", "Terraform", "對整個網際網路開放、公開的儲存桶或資料庫、沒有加密、允許所有動作的權限政策、金鑰直接寫在檔案裡。", "config", (), ("CFG-TF-",), needs="terraform"),
    _c("cfg-android", "容器與部署設定", "AndroidManifest.xml", "除錯模式、允許備份、允許沒有加密的連線、對外開放又沒有權限的元件。",
       "config", ("manifest",), ("MAN0",)),
    _c("cfg-ios", "容器與部署設定", "iOS 的 Info.plist", "整個關掉 HTTPS 的要求(NSAllowsArbitraryLoads)、對某些網域允許 HTTP。",
       "config", ("plist",), ("PLIST0",)),
    _c("cfg-spring", "容器與部署設定", "Spring 的設定檔", "actuator 端點全部開放、錯誤頁面帶出堆疊、H2 主控台打開、安全性設定關掉(.properties 與 application.yml)。",
       "config", ("properties", "yaml"), ("SPR0",)),
    _c("cfg-helm", "容器與部署設定", "Helm 的 values.yaml", "特權模式、以 root 執行、共用節點網路、映像檔沒有固定版本。", "config", ("yaml",), ("HELM0",)),
    _c("cfg-ansible", "容器與部署設定", "Ansible", "shell / command 直接插入變數、關掉憑證驗證、權限 0777、處理密碼的工作沒有 no_log。", "config", ("yaml",), ("ANS0",)),
    _c("cfg-nginx", "容器與部署設定", "Nginx", "列出目錄、舊的 TLS 版本、alias 的 off-by-slash、允許所有網站跨來源存取。", "config", ("nginx",), ("NGX0",)),
    _c("cfg-cfn", "容器與部署設定", "CloudFormation", "公開的 S3、SSH / RDP / 資料庫對網際網路開放、資料庫公開或沒有加密、允許所有動作的政策。", "config", ("yaml",), ("CFN0",)),
    _c("cfg-ci", "容器與部署設定", "GitLab CI、Azure Pipelines、CircleCI 等",
       "PR 的標題或分支名稱被 CI 換進指令(Azure 的 $(…)、CircleCI 的 << … >>、eval)、下載後直接執行、映像檔沒有固定版本、資安檢查失敗也照樣通過。",
       "config", ("yaml",), ("CIW0",)),
    _c("cfg-tf-azure", "容器與部署設定", "Terraform:Azure", "公開存取的儲存體與資料庫、舊的 TLS 版本、SSH / RDP 對網際網路開放的網路規則、允許 HTTP 的網站。",
       "config", ("terraform",), ("TFAZ0",)),
    _c("cfg-tf-gcp", "容器與部署設定", "Terraform:GCP", "開放給 allUsers 的資源、SSH / RDP 對網際網路開放的防火牆、Cloud SQL 允許整個網際網路、資料庫連線沒有強制加密。",
       "config", ("terraform",), ("TFGCP0",)),
    _c("cfg-openapi", "容器與部署設定", "OpenAPI / Swagger 規格", "伺服器用 http://、沒有定義任何驗證方式、會修改資料的端點設成不用驗證、API 金鑰放在查詢參數。",
       "config", ("yaml",), ("OAS0",)),
    _c("cfg-bicep", "容器與部署設定", "Azure Bicep", "儲存體允許匿名讀取、允許 HTTP、舊的 TLS 版本、防火牆或 SSH / RDP 對網際網路開放、參數把密碼寫成預設值。",
       "config", ("bicep",), ("BCP0",)),
    _c("cfg-apache", "容器與部署設定", "Apache", "列出目錄(Options Indexes)、舊的 TLS 版本、<Directory /> 全部開放、允許所有網站跨來源存取。", "config", ("apache",), ("APC0",)),
    _c("cfg-docker-more", "容器與部署設定", "Dockerfile 與 Compose 的權限", "chmod 777、建置時關掉憑證驗證、NODE_TLS_REJECT_UNAUTHORIZED=0、cap_add 加 SYS_ADMIN / ALL、seccomp 或 AppArmor 設成 unconfined。",
       "config", ("dockerfile", "yaml"), ("DKR0", "CMP0")),
    _c("cfg-k8s-more", "容器與部署設定", "Kubernetes 的權限", "加了 SYS_ADMIN、NET_ADMIN、ALL 的 capabilities;沒有 allowPrivilegeEscalation: false。", "config", ("yaml",), ("K8S0",)),
    _c("cfg-env", "容器與部署設定", ".env 檔", "含有密碼的 .env 放在專案資料夾裡。", "config", (), ("CFG-ENV-",), needs="env"),
    # ---- 程式碼衛生 ----
    _c("conflict", "程式碼衛生", "合併衝突的標記", "檔案裡留著 <<<<<<<、>>>>>>>。", "hygiene", (), ("HYG001",)),
    _c("todo", "程式碼衛生", "累積的 TODO 與 FIXME", "同一個檔案有 5 個以上的待辦註記。", "hygiene", ALL_CODE, ("HYG002",)),
    _c("duplicate", "程式碼衛生", "重複的程式碼", "連續 12 行以上內容相同的段落出現在兩個地方。", "hygiene", ALL_CODE, ("HYG003",)),
    _c("ci-config", "程式碼衛生", "專案沒有 CI 設定", "找不到 GitHub Actions、GitLab CI、Jenkins 等持續整合的設定檔。", "hygiene", ALL_CODE, ("CI001",)),
    _c("behaviour", "正確性", "行為和基準不同", "用固定的模擬資料在副本上執行每個函式,結果和以前不一樣就報:抓條件寫反、多跑一圈這類邏輯錯誤。", "behaviour", PY, ("BEH001", "BEH002"), mode="dynamic"),
    _c("prod-timeout", "上線風險", "呼叫外部沒有設逾時", "連網路、伺服器、或執行另一個程式並等它的輸出時沒有給 timeout:對方沒有回應時程式一直等下去。", "production", PY, ('PRD001',)),
    _c("prod-encoding", "上線風險", "開檔沒有指定編碼", "用文字模式讀寫檔案沒有給 encoding:中文 Windows 預設 cp950,讀到 UTF-8 的檔案(emoji、簡體字)就出錯。", "production", PY, ('PRD002',)),
    _c("prod-csv-formula", "上線風險", "匯出 CSV 沒有防公式", "寫進 CSV 的內容以 = + - @ 開頭時,用試算表打開會被當成公式執行(CSV 注入)。", "production", PY, ('PRD013',)),
    _c("prod-cwd", "上線風險", "用相對路徑開檔", "從「啟動時所在的資料夾」找檔案,不是從程式所在的資料夾:用捷徑、排程或服務啟動時找不到。", "production", PY, ('PRD003',)),
    _c("prod-growth", "上線風險", "只進不出的快取", "模組層的容器只會加不會刪、或沒有上限的 @cache:程式開越久記憶體越多。", "production", PY, ('PRD004',)),
    _c("prod-sql-all", "上線風險", "整張表一次全部取回", "SELECT 沒有條件也沒有上限,再 fetchall():資料變多後很慢、吃光記憶體。", "production", PY, ('PRD005',)),
    _c("prod-retry", "上線風險", "失敗就馬上重試", "while True 裡出錯就馬上再試,沒有等待也沒有次數上限:對方故障時 CPU 滿載。", "production", PY, ('PRD006',)),
    _c("prod-threads", "上線風險", "每一筆資料開一個執行緒", "迴圈裡每一圈開一個執行緒或行程:資料多時一次開出幾千個。", "production", PY, ('PRD007',)),
    _c("prod-logs", "上線風險", "記錄檔不輪替", "寫記錄檔卻沒有用會輪替的記錄檔:跑久了把硬碟寫滿。", "production", PY, ('PRD008',)),
    _c("prod-sqlite", "上線風險", "SQLite 多執行緒沒有等待時間", "check_same_thread=False 卻沒有 timeout:同時寫入時馬上 database is locked。", "production", PY, ('PRD009',)),
    _c("prod-ui-thread", "上線風險", "畫面的處理函式裡做慢的事", "Qt 的 Slot 裡直接呼叫網路、子程式、sleep、走訪資料夾:那段時間整個畫面沒有回應。", "production", PY, ('PRD010',)),
    _c("prod-home-path", "上線風險", "寫死某台電腦的路徑", "程式裡寫死 C:/Users/某人/… 這類某個使用者自己電腦上的路徑:換電腦、換帳號就找不到。", "production", PY, ('PRD011',)),
    _c("prod-temp", "上線風險", "暫存檔建了不刪", "mkdtemp() 或 NamedTemporaryFile(delete=False) 沒有刪掉:跑久了暫存空間被塞滿。", "production", PY, ('PRD012',)),
    _c("scale", "正確性", "資料一多就會卡住的寫法", "看寫法找出資料量變大才會出事的地方:迴圈裡在清單裡查找、迴圈裡每一圈都把同一份資料整個掃一遍、畫面一次建立沒有上限的項目、Canvas 和整張捲動內容一樣大。", "scale", ("python", "qml"), ("SCL",)),
    _c("stress", "正確性", "壓力測試:資料一多就變慢或當掉", "把一般的模擬資料放大成 500、2,000、8,000 筆,在副本上執行函式,看時間怎麼長:大約平方成長、大量資料時逾時或當掉就報。", "stress", PY, ("STR001", "STR002", "STR003"), mode="dynamic"),
    _c("ci-tests", "正確性", "專案自己的測試", "把專案複製一份,在副本上執行它的測試,列出失敗與跑不起來的。要在專案設定打開。", "tests", PY, ("CI002", "CI003"), mode="dynamic"),
    _c("no-tests", "程式碼衛生", "專案沒有測試", "整個專案找不到任何測試檔。", "hygiene", ALL_CODE, ("HYG004",)),
    _c("sql-where", "資料庫", "SQL 檔:沒有 WHERE 的 UPDATE 與 DELETE", "會影響整張資料表的敘述。", "hygiene", ("sql",), ("DB006",)),
    _c("sql-drop", "資料庫", "SQL 檔:DROP 與 TRUNCATE", "會刪除資料表或清空資料的敘述。", "hygiene", ("sql",), ("DB007",)),
    _c("sql-migration", "資料庫", "SQL 檔:上線時容易出事的結構修改", "新增不能是空值卻沒有預設值的欄位;刪除欄位。", "hygiene", ("sql",),
       ("DB009", "DB010")),
    _c("hub", "架構", "樞紐模組", "被 10 個以上模組依賴,或依賴 15 個以上模組(20 個模組以上的專案才檢查)。", "graph", ALL_CODE, ("ARCH002",)),
    # ---- 各語言的專業工具(選用) ----
    _c("mypy", "專業工具(選用)", "mypy 型別檢查", "型別對不上、可能是 None 的值直接使用。", "mypy", PY, ("MYPY-",)),
    _c("cppcheck", "專業工具(選用)", "cppcheck", "C 與 C++ 的記憶體錯誤、未初始化、資源洩漏。", "cppcheck", ("c", "cpp"), ("CPPCHECK-",)),
    _c("gosec", "專業工具(選用)", "gosec", "Go 的資安問題。", "gosec", ("go",), ("GOSEC-",)),
    _c("brakeman", "專業工具(選用)", "Brakeman", "Ruby on Rails 的資安問題。", "brakeman", ("ruby",), ("BRAKEMAN-",), needs="rails"),
    _c("osv", "相依套件", "各語言套件的已知漏洞(OSV-Scanner)", "讀取 npm、yarn、pnpm、pip、Go、Maven、NuGet、Composer、Bundler、Cargo 的鎖定檔。", "osv-scanner", (), ("OSV-",), needs="lockfile"),
    # ---- 跨語言 ----
    _c("semgrep", "跨語言規則", "Semgrep 規則庫", "社群維護的資安與錯誤模式,支援多種語言。", "semgrep", ALL_CODE, ("SG-",)),
    # ---- AI 審查 ----
    _c("ai-logic", "AI 審查", "邏輯錯誤", "條件寫反、邊界錯誤、差一錯誤、沒處理空值。", "ai", ALL_CODE, ("AI-logic",), mode="standard"),
    _c("ai-error", "AI 審查", "錯誤處理", "吞掉例外、錯誤訊息洩漏、缺少或無限重試。", "ai", ALL_CODE, ("AI-error-handling",), mode="standard"),
    _c("ai-resource", "AI 審查", "資源管理", "連線、檔案、鎖沒有關閉或釋放。", "ai", ALL_CODE, ("AI-resource",), mode="standard"),
    _c("ai-concurrency", "AI 審查", "並行", "競爭條件、死結風險。", "ai", ALL_CODE, ("AI-concurrency",), mode="standard"),
    _c("ai-security", "AI 審查", "資安", "注入、缺少授權檢查、不安全的反序列化。", "ai", ALL_CODE, ("AI-security",), mode="standard"),
    _c("ai-data", "AI 審查", "資料一致性", "缺少交易、只更新一半。", "ai", ALL_CODE, ("AI-data-consistency",), mode="standard"),
    _c("ai-performance", "AI 審查", "效能", "迴圈裡的 I/O、不必要的全量載入。", "ai", ALL_CODE, ("AI-performance",), mode="standard"),
    _c("ai-maintain", "AI 審查", "可維護性", "命名誤導、重複邏輯。", "ai", ALL_CODE, ("AI-maintainability",), mode="standard"),
    _c("ai-context", "AI 審查", "跨檔案上下文", "審查時附上這個檔案匯入誰、被誰匯入,找跨檔案的問題。", "ai", ALL_CODE, mode="deep"),
    _c("ai-inputs", "AI 審查", "AI 設計模擬資料", "AI 讀函式,設計能走到更多分支的模擬資料,加進行為基準。", "ai", PY, (), mode="full"),
    _c("ai-access", "AI 審查", "身分與權限", "AI 逐一檢查處理外部請求的函式有沒有確認呼叫者的身分與權限。", "ai", PY, (), mode="full"),
    _c("ai-adversary", "AI 審查", "反方審查", "第二個 AI 嘗試推翻每個問題,站不住腳的改列為待確認。", "ai", ALL_CODE, mode="deep"),
    # ---- 流程保證 ----
    _c("readonly", "流程保證", "原始碼沒有被修改", "檢測前後比對每個檔案的雜湊值。", "readonly", ()),
    _c("diff", "流程保證", "和上一次檢測比較", "標出新增、復發、還沒處理和已修好的問題。", "diff", ()),
    _c("hotspot", "流程保證", "熱點檔案", "結合複雜度、近 90 天修改次數和問題密度。", "git", (), needs="git"),
]

NEEDS_REASONS = {
    "requirements": "專案裡沒有 requirements.txt", "package-lock": "專案裡沒有 package-lock.json",
    "lockfile": "專案裡沒有任何相依套件的鎖定檔", "dockerfile": "專案裡沒有 Dockerfile",
    "compose": "專案裡沒有 Docker Compose 檔", "kubernetes": "專案裡沒有 Kubernetes 設定檔",
    "actions": "專案裡沒有 GitHub Actions 流程檔", "terraform": "專案裡沒有 Terraform 檔",
    "env": "專案裡沒有 .env 檔", "rails": "不是 Ruby on Rails 專案(找不到 config/routes.rb)",
    "git": "這個資料夾不是 git 儲存庫;熱點改用複雜度與問題密度計算",
}
AFTER_SCAN_NEEDS = {"tables": "專案裡找不到資料表定義(.sql、SQLAlchemy 或 Django 模型)"}

INSTALL_HINTS = {
    "osv-scanner": "沒有安裝 OSV-Scanner。到 github.com/google/osv-scanner 下載後放進 PATH",
    "cppcheck": "沒有安裝 cppcheck。到 cppcheck.sourceforge.io 下載安裝",
    "gosec": "沒有安裝 gosec。安裝方式:go install github.com/securego/gosec/v2/cmd/gosec@latest",
    "brakeman": "沒有安裝 Brakeman。安裝方式:gem install brakeman",
    "mypy": "沒有安裝 mypy。安裝方式:pip install mypy",
    "semgrep": "沒有安裝 Semgrep。安裝方式:pip install semgrep",
    "gitleaks": "沒有安裝 gitleaks。到 github.com/gitleaks/gitleaks 下載後放進 PATH",
    "pip-audit": "沒有安裝 pip-audit。安裝方式:pip install pip-audit",
    "eslint": "沒有安裝 ESLint。安裝方式:npm install -g eslint",
    "npm-audit": "沒有安裝 npm(Node.js)",
    "ruff": "沒有安裝 Ruff。安裝方式:pip install ruff",
    "bandit": "沒有安裝 Bandit。安裝方式:pip install bandit",
}
ALWAYS_AVAILABLE = {"secrets", "taint", "dbschema", "graph", "radon", "size", "deps", "jsbasic", "readonly", "diff", "deep", "supply",
                    "patterns", "config", "hygiene"}


_WHICH: dict[str, tuple[float, str | None]] = {}
WHICH_SECONDS = 120


def _which(name: str) -> str | None:
    """shutil.which,但兩分鐘內問過的直接用上次的答案:Windows 上每問一次要把 PATH 的每個資料夾都找一遍,
    開專案、切到檢測台時會問十幾個工具,在畫面的執行緒上要零點幾秒。剛裝好的工具最多兩分鐘後就看得到。"""
    now = time.monotonic()
    hit = _WHICH.get(name)
    if hit is None or now - hit[0] > WHICH_SECONDS:
        hit = (now, shutil.which(name))
        _WHICH[name] = hit
    return hit[1]


def tool_availability() -> dict[str, str]:
    """這台電腦現在能不能執行每個工具。回傳 {工具: "" 或不能執行的原因}。"""
    offline = os.environ.get("CODEREVIEW_OFFLINE") == "1"
    result = {name: "" for name in ALWAYS_AVAILABLE}
    for module in ("ruff", "bandit"):
        result[module] = "" if importlib.util.find_spec(module) else INSTALL_HINTS[module]
    result["pip-audit"] = ("離線模式不執行" if offline else
                           "" if importlib.util.find_spec("pip_audit") else INSTALL_HINTS["pip-audit"])
    result["semgrep"] = ("離線模式不執行" if offline else "" if _which("semgrep") else INSTALL_HINTS["semgrep"])
    result["gitleaks"] = "" if _which("gitleaks") else INSTALL_HINTS["gitleaks"]
    result["eslint"] = "" if _which("eslint") else INSTALL_HINTS["eslint"]
    result["npm-audit"] = ("離線模式不執行" if offline else "" if _which("npm") else INSTALL_HINTS["npm-audit"])
    result["git"] = "" if _which("git") else "沒有安裝 git"
    result["osv-scanner"] = ("離線模式不執行" if offline else "" if _which("osv-scanner") else INSTALL_HINTS["osv-scanner"])
    for tool in ("cppcheck", "gosec", "brakeman"):
        result[tool] = "" if _which(tool) else INSTALL_HINTS[tool]
    result["mypy"] = "" if importlib.util.find_spec("mypy") else INSTALL_HINTS["mypy"]
    result["ai"] = ""
    for name in os.environ.get("CODEREVIEW_SKIP_TOOLS", "").split(","):      # 放在最後:使用者的設定要蓋過上面的預設(包含 ai)
        if name.strip():
            result[name.strip()] = "已用 CODEREVIEW_SKIP_TOOLS 設定為不執行"
    return result


def check_for(finding: dict) -> str:
    """這個問題屬於哪一個檢查項目(取規則代號最吻合的那一項);找不到回傳空字串。"""
    return _check_for(finding["source"], finding["rule_id"])


@functools.lru_cache(maxsize=4096)
def _check_for(source: str, rule_id: str) -> str:
    """同樣的來源與規則代號答案一定一樣:記住。大型專案開啟時有幾萬個問題,
    每個都掃一遍全部的檢查項目(470 萬次字串比對)要 1.6 秒,而且是在畫面的執行緒上。"""
    best, best_length = "", -1
    for check in CATALOG:
        if check.source and source != check.source:
            continue
        for prefix in check.rules:
            if rule_id.startswith(prefix) and len(prefix) > best_length:
                best, best_length = check.id, len(prefix)
    return best


def _not_applicable(check, languages: set[str], has: set[str], tools: dict | None, wanted: list[str]) -> str:
    """這個專案不適用這項檢查的原因(沒有那種語言的檔案、缺少需要的條件);適用時是空字串。"""
    if check.languages and not languages & set(check.languages):
        return f"專案裡沒有 {'、'.join(wanted[:3])}{' 等' if len(wanted) > 3 else ''}檔案"
    if check.needs in NEEDS_REASONS and check.needs not in has:
        return NEEDS_REASONS[check.needs]
    if check.needs in AFTER_SCAN_NEEDS and tools is not None and check.needs not in has:
        return AFTER_SCAN_NEEDS[check.needs]
    return ""


def _not_run(check, mode: str, context: dict, tools: dict | None, unavailable: dict) -> tuple[str, str] | None:
    """適用但這次沒有執行(或執行失敗):(notrun | failed, 原因);有執行是 None。"""
    if MODE_RANK[mode] < MODE_RANK[check.mode]:
        return "notrun", f"{MODE_NAMES[mode]}檢測不包含,{MODE_NAMES[check.mode]}檢測才會執行"
    if check.tool == "ai" and not context.get("ai_ready", True):
        return "notrun", "還沒有設定 AI(到「設定」貼上 Claude 金鑰或改用 Ollama)"
    if tools is not None and tools.get(check.tool) == "failed":
        return "failed", "工具執行失敗,這次沒有結果"
    if tools is not None and tools.get(check.tool, "ran") == "skipped":
        return "notrun", unavailable.get(check.tool) or INSTALL_HINTS.get(check.tool, "這次沒有執行")
    if tools is None and unavailable.get(check.tool):
        return "notrun", unavailable[check.tool]
    return None


def _special_cases(check, context: dict, state: str, reason: str, count: int) -> tuple[str, str, int]:
    """檢測之後的兩個特例:唯讀檢查發現檔案被改了;第一次檢測沒有可以比較的對象。"""
    if check.id == "readonly" and state == "clean" and context.get("changed"):
        return "found", reason, len(context["changed"])
    if check.id == "diff" and context.get("first_scan"):
        return "na", "這是第一次檢測,沒有可以比較的對象", count
    return state, reason, count


def evaluate(context: dict, findings: list[dict] | None = None) -> list[dict]:
    """算出每個檢查項目的狀態。

    context:
      languages  專案裡有哪些語言(集合)
      mode       檢測方式
      tools      {工具: "ran" | "skipped" | "failed"};檢測前預估時可以省略,改用 unavailable
      unavailable {工具: 原因};tool_availability() 的結果
      has        專案具備的條件(集合):requirements / package-lock / tables / git
      ai_ready   有沒有可用的 AI
    findings 省略時是「檢測前的預估」:只回報會不會執行,不會有 found 與 clean。
    """
    languages = set(context.get("languages", ()))
    mode = context.get("mode", "quick")
    tools = context.get("tools")
    unavailable = context.get("unavailable") or {}
    has = set(context.get("has", ()))
    rows = []
    counts: dict[str, int] = {}
    for finding in findings or []:
        best = _check_for(finding["source"], finding["rule_id"])          # 記住的結果:幾萬筆問題也很快
        if best:
            counts[best] = counts.get(best, 0) + 1
    for check in CATALOG:
        state, count = "clean", 0
        wanted = [LANGUAGE_NAMES[lang] for lang in check.languages]
        reason = _not_applicable(check, languages, has, tools, wanted)
        blocked = None if reason else _not_run(check, mode, context, tools, unavailable)
        if reason:
            state = "na"
        elif check.id == "no-tests" and findings is not None and "tests" in has:
            state = "clean"
        elif blocked:
            state, reason = blocked
        elif findings is None:
            state = "planned"
        else:
            count = counts.get(check.id, 0)
            state = "found" if count else "clean"
        if findings is not None:
            state, reason, count = _special_cases(check, context, state, reason, count)
        rows.append({
            "id": check.id, "group": check.group, "name": check.name, "what": check.what,
            "languages": "、".join(wanted) if wanted else "全部",
            "tool": check.tool, "state": state, "reason": reason, "count": count,
            "rules": list(check.rules), "source": check.source,
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    return {"total": len(rows),
            "ran": sum(1 for r in rows if r["state"] in ("found", "clean", "planned")),
            "found": sum(1 for r in rows if r["state"] == "found"),
            "na": sum(1 for r in rows if r["state"] == "na"),
            "notrun": sum(1 for r in rows if r["state"] in ("notrun", "failed"))}


# 每種語言的專業工具(選用)
LANGUAGE_TOOLS = {
    "python": ["ruff", "bandit", "mypy", "pip-audit"], "javascript": ["eslint", "npm-audit"],
    "typescript": ["eslint", "npm-audit"], "go": ["gosec"], "c": ["cppcheck"], "cpp": ["cppcheck"],
    "ruby": ["brakeman"], "java": [], "csharp": [], "php": [], "kotlin": [], "swift": [], "rust": [], "scala": [], "elixir": [], "groovy": [], "perl": [], "lua": [], "dart": [],
}
TOOL_NAMES = {"ruff": "Ruff", "bandit": "Bandit", "mypy": "mypy", "pip-audit": "pip-audit", "eslint": "ESLint",
              "npm-audit": "npm audit", "gosec": "gosec", "cppcheck": "cppcheck", "brakeman": "Brakeman",
              "semgrep": "Semgrep", "osv-scanner": "OSV-Scanner"}


GRAPH_LANGUAGES = ("python", "javascript", "typescript", "java", "csharp", "go", "c", "cpp", "php", "ruby", "kotlin", "scala", "dart", "lua", "perl", "groovy", "elixir",
                   "rust")     # Swift 沒有檔案層級的匯入(同一個模組的檔案互相看得到),依賴圖上沒有線


def language_support(unavailable: dict[str, str], counts: dict[str, int] | None = None) -> list[dict]:
    """Argus 支援的每一種程式語言(不管這個專案有沒有):內建規則有幾條、依賴圖、資料流、外部工具、AI。
    score 是 1 到 5 的檢查深度(內建規則、依賴圖、AI 各一分;有專用的外部工具加一分;有資料流分析加一分)。
    checks 是檢查項目總表裡適用這個語言的項目數;files 是目前專案裡這種語言的檔案數。"""
    from codereview.analyzers import patterns

    counts = counts or {}
    rules = {language: sum(language in langs for _topic, langs, _severity, _pattern in patterns._RULES) for language in ALL_CODE}
    rows = []
    for language in ALL_CODE:
        tools = LANGUAGE_TOOLS.get(language, [])
        dataflow = language == "python" or language in FLOW_LITE      # 第 19 代起其他語言有資料流(第 26 代起部分跨檔案)
        graph = language in GRAPH_LANGUAGES             # 第 19 代起 Kotlin、Scala、Rust 有匯入的線;Swift 沒有
        rows.append({
            "language": language, "label": LANGUAGE_NAMES[language], "rules": rules[language],
            "dataflow": dataflow, "graph": graph, "ai": True,
            "depth": "深" if dataflow else "中" if tools else "淺", "score": 2 + graph + bool(tools) + dataflow,
            "checks": sum(1 for c in CATALOG if not c.languages or language in c.languages),
            "files": int(counts.get(language, 0)),
            "tools": [{"name": TOOL_NAMES[t], "installed": not unavailable.get(t)} for t in tools],
        })
    return rows


def other_support() -> list[dict]:
    """程式語言以外會檢查的檔案:設定檔、SQL、QML。從檢查項目總表整理。"""
    out = []
    for check in CATALOG:
        # 設定檔與 SQL 的項目;QML 沒有自己的項目,看語言裡有沒有 qml(例如 scale)。db-pk 這類也看語言裡的 sql
        # 第 18 代:腳本、notebook、畫面樣板也列(它們只有自己的那幾項,不算程式語言)
        if check.id.startswith(("cfg-", "sql-")) or {"qml", "sql", "notebook", "vue", "shell"} & set(check.languages):
            out.append({"id": check.id, "name": check.name, "what": check.what})
    return out


def language_depth(counts: dict[str, int], unavailable: dict[str, str]) -> list[dict]:
    """專案裡每種程式語言被檢查到什麼程度(檔案多的在前)。"""
    rows = []
    for language, files in sorted(counts.items(), key=lambda kv: -kv[1]):
        if language not in ALL_CODE:
            continue
        tools = LANGUAGE_TOOLS.get(language, []) + ["semgrep", "osv-scanner"]
        rows.append({
            "language": language, "label": LANGUAGE_NAMES[language], "files": files,
            "builtin": True, "graph": True, "dataflow": language == "python", "ai": True,
            "tools": [{"name": TOOL_NAMES[t], "installed": not unavailable.get(t)} for t in tools],
            "suggest": [unavailable[t] for t in LANGUAGE_TOOLS.get(language, []) if unavailable.get(t)
                        and "安裝" in unavailable[t]],
        })
    return rows
