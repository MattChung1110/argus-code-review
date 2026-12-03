"""規則產生的問題說明、風險、建議的英文(標題已經有英文的那些規則;依四個真實專案統計,最常出現的)。

鍵是程式裡的原句樣板(值寫成 {},一個字都不能差;測試會核對它真的出現在程式裡),值是英文,{0}、{1}… 指第幾個值。
說明可能有好幾段(例如後面加上反方審查的意見):一段一段比對,比對不到的那段照原文。
"""
from __future__ import annotations

PARAGRAPHS: dict[str, str] = {
    # 複雜度、長度
    "{} 的循環複雜度為 {}。": "{0} has a cyclomatic complexity of {1}.",
    "分支過多的函式很難完整測試,修改時容易漏掉某個情況而產生 BUG。":
        "A function with this many branches is hard to test fully; a change can easily miss a case and introduce a bug.",
    "把不同情況拆成小函式,或用對照表取代一長串 if/elif。":
        "Split the cases into small functions, or replace the long if/elif chain with a lookup table.",
    "認知複雜度 {}(超過 {} 就算高)。它量的是「人要記住多少層條件才看得懂」:每個 if、迴圈、except 加 1,包在越多層裡面加越多。":
        "Cognitive complexity {0} (above {1} counts as high). It measures how many nested conditions a reader must keep "
        "in mind: each if, loop and except adds 1, and more for every level of nesting.",
    "越難讀的函式越容易改錯,審查的人也越容易漏看。":
        "The harder a function is to read, the easier it is to change it wrongly, and for reviewers to miss things.",
    "把內層的判斷抽成有名字的小函式,或用提早 return 減少巢狀。":
        "Move inner checks into small named functions, or return early to reduce nesting.",
    "{} 有 {} 行,超過 {} 行。": "{0} has {1} lines, more than {2}.",
    "太長的函式通常同時做好幾件事,很難看懂也很難測試,修改時容易顧此失彼。":
        "A very long function usually does several things at once; it is hard to read and test, and a fix in one place "
        "easily breaks another.",
    "依步驟拆成幾個小函式,每個只做一件事。": "Split it by step into small functions that each do one thing.",
    "這個檔案有 {} 行,超過 {} 行。": "This file has {0} lines, more than {1}.",
    "過大的檔案通常責任過多,多人同時修改時容易衝突。":
        "An oversized file usually has too many responsibilities, and people editing it at the same time collide.",
    "依功能拆成幾個模組。": "Split it into several modules by feature.",
    "參數有 {} 個(超過 {} 個就算多):{}。": "{0} parameters (more than {1} counts as many): {2}.",
    "呼叫的地方很容易把順序放錯,而且同型別的參數放錯位置不會報錯。":
        "Callers can easily pass them in the wrong order, and swapping parameters of the same type raises no error.",
    "把相關的參數包成一個物件,或改成只能用名稱傳。":
        "Group related parameters into one object, or make them keyword-only.",
    # 測試
    "這個測試裡沒有 assert,也沒有預期會丟出例外的寫法:它只確認程式跑得完,不確認結果對不對。":
        "This test has no assert and expects no exception: it only checks that the code runs, not that the result is right.",
    "被測的函式算錯了,這個測試還是會通過。": "If the tested function computes the wrong result, this test still passes.",
    "加上對回傳值或狀態的檢查。": "Add checks on the return value or the resulting state.",
    # 資料庫
    "SQL 裡用到資料表 {},但專案的 .sql 與 ORM 模型裡都沒有它的定義。":
        "The SQL uses table {0}, but neither the project's .sql files nor its ORM models define it.",
    "可能是打錯表名、表已經被移除,或結構定義沒有進版本控制;執行到這裡會失敗。":
        "The table name may be misspelled, the table may have been removed, or its schema is not in version control; "
        "this code will fail when it runs.",
    "確認資料表名稱;如果資料表確實存在,把它的建立語法或 ORM 模型加進專案。":
        "Check the table name; if the table does exist, add its CREATE statement or ORM model to the project.",
    "每跑一圈就查一次資料庫(N+1 查詢)。": "The database is queried once per loop iteration (an N+1 query).",
    "資料一多,查詢次數跟著等比增加,頁面或批次會明顯變慢,也會拖累資料庫。":
        "As data grows, the number of queries grows with it; pages and batch jobs slow down and load the database.",
    "把迴圈外先查好需要的資料(IN 條件或 JOIN),或改用批次寫入 executemany。":
        "Fetch what you need before the loop (an IN condition or a JOIN), or write in batches with executemany.",
    "這個敘述會影響整張資料表的每一筆資料。": "This statement affects every row in the table.",
    "執行後整張表的資料都會被改掉或刪掉,通常無法復原。":
        "Running it changes or deletes the whole table, usually with no way back.",
    "加上 WHERE 條件;如果真的要處理整張表,在註解寫明原因。":
        "Add a WHERE condition; if you really mean the whole table, explain why in a comment.",
    "查詢沒有列出需要的欄位。": "The query does not list the columns it needs.",
    "資料表加欄位後,查詢會多拿不需要的資料;依欄位順序取值的程式也可能壞掉。":
        "When columns are added, the query fetches data it does not need, and code that reads columns by position may break.",
    "明確列出需要的欄位。": "List the columns you need explicitly.",
    "{}.{} 參照 {},但這個欄位沒有索引。": "{0}.{1} references {2}, but this column has no index.",
    "用這個欄位 JOIN 或刪除被參照的資料時,資料庫必須掃過整張表。":
        "Joining on this column, or deleting the referenced rows, makes the database scan the whole table.",
    "替 {}.{} 建立索引。": "Create an index on {0}.{1}.",
    # 外部輸入
    "{} 沒有經過驗證或轉換,就傳進第 {} 行的 {}()。": "{0} reaches {2}() on line {1} without validation or conversion.",
    "{} 沒有經過驗證或轉換,就傳給第 {} 行的 {}();它在{}把這個值傳進 {}()。":
        "{0} is passed to {2}() on line {1} without validation or conversion; it passes the value on to {4}() at {3}.",
    "攻擊者可以在輸入裡夾帶指令,在伺服器上執行任意程式。":
        "An attacker can smuggle commands into the input and run any program on the server.",
    "改用 subprocess.run([...]) 的清單形式並避免 shell=True,或先用白名單檢查輸入。":
        "Use the list form subprocess.run([...]) without shell=True, or check the input against an allow list first.",
    "攻擊者可以讓伺服器去連內部網路的服務(SSRF)。":
        "An attacker can make the server connect to services on the internal network (SSRF).",
    "用白名單限制可以連線的主機。": "Limit the hosts it may connect to with an allow list.",
    "攻擊者可以用 ../ 讀寫預期以外的檔案(路徑穿越)。":
        "An attacker can use ../ to read or write files outside the intended folder (path traversal).",
    "只取檔名(os.path.basename 或 secure_filename),並確認解析後的路徑仍在允許的資料夾內。":
        "Keep only the file name (os.path.basename or secure_filename), and check that the resolved path stays inside "
        "the allowed folder.",
    "值來自命令列參數:打參數的人就是執行程式的人,桌面程式與命令列工具本身沒有越權,所以只算低。"
    "只有這支程式會被別人用參數呼叫時(網頁後端、排程拼出指令列)才有下面的風險。":
        "The value comes from command-line arguments: whoever types them is the person running the program, so a desktop "
        "app or command-line tool gains nothing, and this counts as low. The risk below applies only when someone else "
        "calls this program with arguments (a web backend or a scheduler building the command line).",
    # 架構
    "{} 被 {} 個模組匯入,自己匯入 {} 個模組。": "{0} is imported by {1} modules and imports {2} modules itself.",
    "改動它會影響很多地方,任何錯誤的影響範圍都很大。": "Changing it affects many places, so any mistake spreads widely.",
    "讓它的介面保持穩定並補足測試;考慮把不相關的功能拆出去。":
        "Keep its interface stable and well tested; consider moving unrelated features out of it.",
    "它知道太多其他模組的細節,其他模組一改它就可能要跟著改。":
        "It knows too much about other modules; when they change, it probably has to change too.",
    "把職責拆開,或在中間加一層介面,減少直接依賴。":
        "Split its responsibilities, or put an interface in between to reduce direct dependencies.",
    "以下模組互相匯入,形成循環:{}": "These modules import each other in a cycle: {0}",
    "循環依賴會造成匯入順序錯誤、難以測試與拆分,修改其中一個模組容易連帶影響其他模組。":
        "Circular dependencies cause import-order errors and make code hard to test and split; changing one module "
        "easily affects the others.",
    "把共用的部分抽到新的模組,或改用依賴注入,讓依賴方向保持單向。":
        "Move the shared part into a new module, or use dependency injection, so dependencies point one way.",
    # 邏輯
    "這裡用兩次 time.time() 的差當成經過的時間。time.time() 是系統時間,會被校時或手動調整。":
        "The difference between two time.time() calls is used as elapsed time. time.time() is the system clock, which "
        "can be synced or changed by hand.",
    "系統時間往回調時會算出負的時間,往前調時會算出很大的值:逾時判斷、重試的間隔、效能數字都會錯。":
        "If the clock moves back you get negative time, and if it moves forward you get huge values: timeouts, retry "
        "intervals and performance numbers all go wrong.",
    "量時間長度改用 time.monotonic() 或 time.perf_counter()。":
        "Measure durations with time.monotonic() or time.perf_counter().",
    "{} 是空的時候,len({}) 是 0,這一行會丟出 ZeroDivisionError。這個函式裡沒有任何條件檢查過 {}。":
        "When {0} is empty, len({1}) is 0 and this line raises ZeroDivisionError. Nothing in this function checks {2}.",
    "呼叫的人只要傳進空的資料,函式就會失敗。": "The function fails as soon as a caller passes empty data.",
    "先判斷 if not {}: 再決定要回傳什麼。": "Check if not {0}: first, then decide what to return.",
    "浮點數的計算有誤差(0.1 + 0.2 不等於 0.3),兩邊看起來一樣的數,比起來可能不相等。":
        "Floating-point arithmetic is inexact (0.1 + 0.2 is not 0.3), so numbers that look equal may compare unequal.",
    "金額、比例這類判斷會時對時錯。": "Checks on amounts or ratios will be right only some of the time.",
    "金額改用 Decimal 或整數(分);其他情況用 math.isclose()。":
        "Use Decimal or integer cents for money; use math.isclose() elsewhere.",
    "樣式 {} 的括號裡面有不限次數的重複,括號外面又接一個不限次數的重複。":
        "Pattern {0} has an unbounded repeat inside a group that is itself repeated without bound.",
    "遇到幾十個字元、最後不符合的輸入時,比對的時間會指數成長,一個請求就能占住一個 CPU(ReDoS)。":
        "For an input of a few dozen characters that fails at the end, matching time grows exponentially, and one "
        "request can tie up a CPU (ReDoS).",
    "把內層或外層的重複改成有上限,或改寫成不會重疊的樣式;輸入先限制長度。":
        "Bound the inner or outer repeat, or rewrite it so the alternatives cannot overlap; limit input length first.",
    # 機密與日誌
    "第 {} 行出現{}(內容已遮罩)。": "Line {0} contains {1} (the value is masked).",
    "程式碼會被複製、備份、送進版本控制;寫在裡面的密碼等於公開,任何拿到程式碼的人都能使用。":
        "Code gets copied, backed up and committed; a password written in it is effectively public, usable by anyone "
        "who has the code.",
    "把值移到環境變數或密碼管理服務,並更換這組已經外洩的密碼或金鑰。":
        "Move the value into an environment variable or a secrets manager, and replace the leaked password or key.",
    "第 {} 行符合「{}」的寫法(樣式比對,請確認是否真的有問題)。":
        "Line {0} matches the “{1}” pattern (pattern match; check whether it is a real problem).",
    "日誌通常保存很久、很多人看得到;密碼或權杖寫進去之後等於外洩。":
        "Logs are kept for a long time and many people can read them; a password or token written there is leaked.",
    "不要記錄密碼、權杖、卡號;需要追查時只記錄遮罩後的值。":
        "Never log passwords, tokens or card numbers; log masked values when you need to trace something.",
    # 品質門檻的原因(findings/gate.py)
    "這次新增了 {} 個嚴重問題。": "{0} new critical finding(s) in this scan.",
    "這次新增了 {} 個高風險問題。": "{0} new high-risk finding(s) in this scan.",
    "這次新增了 {} 組循環依賴。": "{0} new circular dependency group(s) in this scan.",
    "還有 {} 個嚴重問題沒有處理。": "{0} critical finding(s) still open.",
    "健康分數從 {} 降到 {},下降超過 {} 分。": "Health score fell from {0} to {1}, a drop of more than {2} points.",
    "有 {} 個嚴重問題。": "{0} critical finding(s).",
    "健康分數 {},低於這個專案設定的最低分數 {}。": "Health score {0} is below this project's minimum of {1}.",
    "上次有執行、這次沒有執行的檢查:{}。這些檢查原本抓得到的新問題,這次不會被發現。":
        "Checks that ran last time but not this time: {0}. New problems they would catch are not found this time.",
    "這次檢測前的自我檢查沒有通過,部分檢查引擎可能沒有正常運作,結果可能不完整。":
        "The self-check before this scan failed; some engines may not have worked, so results may be incomplete.",
    "沒有新增嚴重或高風險問題,分數也沒有明顯下降。": "No new critical or high-risk findings, and no clear drop in score.",
    "目前沒有嚴重問題。": "No critical findings right now.",
    # 檢測本身補上的門檻提醒(scan._gate_warnings)
    "有 {} 項檢查在 {} 個檔案上出錯,那些檔案的這幾項檢查這次沒有做完,沿用上一次的結果;細節在檢測過程與「每一次執行」裡。":
        "{0} check(s) failed on {1} file(s); for those files these checks did not finish and last time's results are "
        "kept. Details are in the scan log and under Every run.",
    "這次只檢查了 {} 個檔案(按模組),其餘 {} 個檔案沿用上一次的結果。":
        "Only {0} file(s) were checked this time (by module); the other {1} keep last time's results.",
    "這次只檢查了 {} 個檔案,其餘 {} 個檔案沿用上一次的結果。":
        "Only {0} file(s) were checked this time; the other {1} keep last time's results.",
    "有 {} 個改過的檔案不在這次的範圍:{}…。它們的問題是上一次的,裡面改了什麼這次沒有檢查。":
        "{0} changed file(s) are outside this scan's scope: {1}…. Their findings are from last time; the changes were "
        "not checked.",
    "有 {} 個改過的檔案不在這次的範圍:{}。它們的問題是上一次的,裡面改了什麼這次沒有檢查。":
        "{0} changed file(s) are outside this scan's scope: {1}. Their findings are from last time; the changes were "
        "not checked.",
    "有 {} 個不在檢測範圍的檔案和上次不一樣(被設定排除、太大,或是產生的檔案):{}…。裡面改了什麼,這次沒有檢查。":
        "{0} file(s) outside the scan (excluded, too large or generated) changed since last time: {1}…. Their "
        "contents were not checked.",
    "有 {} 個不在檢測範圍的檔案和上次不一樣(被設定排除、太大,或是產生的檔案):{}。裡面改了什麼,這次沒有檢查。":
        "{0} file(s) outside the scan (excluded, too large or generated) changed since last time: {1}. Their "
        "contents were not checked.",
    # 沒人用、套件、衛生
    "整個專案(含設定檔與樣板)找不到任何地方提到 {}。": "Nothing in the whole project (including config files and templates) mentions {0}.",
    "沒人用的程式還是要維護、要讀、要掃漏洞;它也可能是忘了接上去的功能。":
        "Unused code still has to be maintained, read and scanned for vulnerabilities; it may also be a feature someone "
        "forgot to wire up.",
    "確認沒有從外部(其他專案、指令列、反射)呼叫之後刪掉。":
        "Delete it once you have confirmed nothing calls it from outside (other projects, the command line, reflection).",
    "程式匯入 {},但 {} 裡沒有它(也沒有它常見的套件名稱 {})。":
        "The code imports {0}, but {1} does not list it (nor its usual package name {2}).",
    "在開發的電腦上剛好有裝所以能跑;換一台機器或部署時會出現 ModuleNotFoundError。也可能是靠別的套件順便裝進來的,那個套件改版就會不見。":
        "It runs because it happens to be installed on the development machine; on another machine or in deployment "
        "you get ModuleNotFoundError. It may also arrive only as a dependency of another package and vanish when that "
        "package changes.",
    "把它加進 {} 並指定版本。": "Add it to {0} with a pinned version.",
    "{} 第 {} 行沒有用 == 指定版本。": "{0} line {1} does not pin a version with ==.",
    "每次安裝可能拿到不同版本,今天能跑的程式明天可能因為套件更新而壞掉,也無法重現問題。":
        "Each install may get a different version: code that works today may break tomorrow after an update, and "
        "problems cannot be reproduced.",
    "改成明確的版本,例如 {}==x.y.z,並定期更新。": "Pin an exact version such as {0}==x.y.z, and update it regularly.",
    "從第 {} 行開始的 {} 行以上,和 {} 的內容相同。": "{1} or more lines starting at line {0} are identical to {2}.",
    "同一段邏輯存在兩份,之後修 BUG 或改規則時很容易只改到其中一份。":
        "The same logic exists twice; a later bug fix or rule change easily updates only one copy.",
    "把共用的部分抽成一個函式或模組,兩邊都呼叫它。":
        "Move the shared part into one function or module and call it from both places.",
    "這個檔案有 {} 個待辦註記,第一個在第 {} 行。": "This file has {0} TODO notes; the first is on line {1}.",
    "待辦註記累積代表有已知但沒處理的問題;時間久了沒有人記得當初的脈絡。":
        "Piled-up TODO notes mean known problems nobody handled; over time no one remembers the context.",
    "把還需要做的移到工作追蹤系統,已經不需要的刪掉。":
        "Move what still needs doing into your issue tracker and delete the rest.",
}

# 沒有 AI 時的主管摘要(ai/extras.fallback_summary 的固定句型)
PARAGRAPHS.update({
    "健康分數 {} 分,共有 {} 個待處理的問題(嚴重 {}、高 {}、中 {}、低 {})。":
        "Health score {0}, with {1} open finding(s) (critical {2}, high {3}, medium {4}, low {5}).",
    "架構上有 {} 組循環依賴。": "The architecture has {0} circular dependency group(s).",
    "有 {} 條外部輸入未經驗證就到達危險操作的路徑,應優先處理。":
        "{0} path(s) carry unvalidated external input to a dangerous operation; deal with these first.",
    "和上次比,新增 {} 個、修好 {} 個、復發 {} 個,還有 {} 個沒處理。":
        "Since last time: {0} new, {1} fixed, {2} reappeared, {3} still open.",
    # scan.py 的 AI-CAP 說明(第 37 代 R5-1)
    "AI 費用達到設定的上限 US${},第 {} 個檔案起({} 個)沒有送 AI 審查。":
        "AI cost reached the set limit of US${0}; from file {1} on ({2} files) nothing was sent for AI review.",
})

# 第 36 代(R5-1):英文的 HTML 報告裡還是中文的說明(樣本專案 demo_shop 與範例專案看得到的規則)
PARAGRAPHS.update({
    # 外部輸入流到危險的地方(dataflow/taint.py 的 SINKS)
    "攻擊者可以改寫查詢,讀出、竄改或刪除資料庫內容(SQL 注入)。":
        "An attacker can rewrite the query to read, alter or delete database contents (SQL injection).",
    "改用參數化查詢,例如 cur.execute(\"... WHERE id = ?\", (value,)),不要用字串組合。":
        "Use a parameterised query such as cur.execute(\"... WHERE id = ?\", (value,)) instead of building the string.",
    "攻擊者可以執行任意 Python 程式。": "An attacker can run any Python code.",
    "不要對外部輸入使用 eval/exec;需要解析資料時改用 json 或 ast.literal_eval。":
        "Never use eval/exec on external input; to parse data use json or ast.literal_eval.",
    "pickle 或不安全的 YAML 載入會執行資料裡夾帶的程式。":
        "Loading pickle or unsafe YAML runs code smuggled inside the data.",
    "外部資料改用 json;YAML 使用 yaml.safe_load。": "Use json for external data; for YAML use yaml.safe_load.",
    "攻擊者可以注入腳本或樣板語法,竊取使用者的登入狀態。":
        "An attacker can inject script or template syntax and steal users' sessions.",
    "用 render_template 搭配變數,讓樣板引擎自動跳脫。":
        "Use render_template with variables so the template engine escapes them automatically.",
    "攻擊者可以做一個看起來是你們網站的連結,點了之後被轉到釣魚網站(開放式轉址)。":
        "An attacker can craft a link that looks like your site but sends people to a phishing site (open redirect).",
    "只允許轉到站內的路徑(檢查開頭是單一個 /,而且不是 //),或用白名單限制目的地。":
        "Only allow paths on your own site (a single leading /, not //), or limit destinations with an allow list.",
    # JavaScript 的基本檢查(analyzers/extra_checks.py)
    "第 {} 行{}。": "Line {0}: {1}.",
    "第 {} 行:{}。": "Line {0}: {1}.",           # 設定檔與基礎設施的檢查(值是問題的標題)
    "第 {} 行:{} → 這裡。同一個檔案裡逐行追到的(JavaScript / TypeScript 另外追相對路徑的具名匯入),請確認中間有沒有檢查。":
        "Line {0}: {1} → here. Traced line by line within this file (JavaScript / TypeScript also follow named imports "
        "of relative paths); check whether anything validates it in between.",
    "字串內容如果來自使用者或網路,等於讓對方在頁面或伺服器上執行任意程式。":
        "If the string comes from a user or the network, they can run any code on the page or the server.",
    "改用 JSON.parse 解析資料,或用物件對照表取代動態程式碼。":
        "Parse data with JSON.parse, or replace the dynamic code with a lookup object.",
    "內容如果包含使用者輸入,對方可以注入腳本,竊取登入狀態或竄改畫面(XSS)。":
        "If the content includes user input, an attacker can inject script to steal sessions or change the page (XSS).",
    "改用 textContent,或在放進 HTML 前先做跳脫與過濾。":
        "Use textContent, or escape and filter the content before putting it into HTML.",
    "document.write 會直接把字串當成 HTML,容易造成 XSS,也會拖慢頁面載入。":
        "document.write treats the string as HTML, which invites XSS and slows page loading.",
    "改用 DOM API 建立元素。": "Create elements with the DOM API instead.",
    # 上線風險(analyzers/prod_checks.py)
    "{}(...) 沒有給 timeout:對方(網站、伺服器、外部程式)沒有回應時,這裡會一直等下去,不會出錯也不會結束。":
        "{0}(...) has no timeout: if the other side (a website, server or external program) stops answering, this "
        "waits forever without failing or finishing.",
    "開發時對方都正常,看不出來;上線後只要網路不穩、對方當掉或外部程式卡住,這個功能(甚至整個程式)就停住,使用者只看到沒有回應。":
        "During development the other side always answers, so nothing shows; in production a flaky network, a crashed "
        "server or a stuck program freezes this feature (or the whole program) and users just see no response.",
    "加上 timeout=(秒數),並處理逾時的例外(提示使用者、重試幾次或放棄)。":
        "Add timeout=(seconds) and handle the timeout exception (tell the user, retry a few times or give up).",
    "用文字模式讀寫檔案,沒有給 encoding:Windows(中文版)預設用 cp950,Linux、macOS 預設用 UTF-8。":
        "A file is read or written in text mode without an encoding: Windows uses the system code page (cp950 on "
        "Traditional Chinese Windows), while Linux and macOS use UTF-8.",
    "在自己的電腦上讀寫自己產生的檔案沒問題;換到另一台電腦、或讀到別人產生的 UTF-8 檔案(emoji、簡體字、日文)時,會出現 UnicodeDecodeError 或寫出亂碼。":
        "Reading your own files on your own computer works; on another computer, or with UTF-8 files made by someone "
        "else (emoji, other scripts), you get UnicodeDecodeError or garbled output.",
    "加上 encoding=\"utf-8\"(要和其他程式交換的檔案依對方的編碼);讀不確定來源的檔案時再加 errors=\"replace\"。":
        "Add encoding=\"utf-8\" (or the other program's encoding for files you exchange); add errors=\"replace\" when "
        "the source of a file is uncertain.",
    # 資料庫結構(dbschema/extract.py)
    "{} 的定義裡找不到主鍵。": "The definition of {0} has no primary key.",
    "沒有主鍵就無法唯一指出一筆資料,容易出現重複資料,更新與刪除也可能影響到多筆。":
        "Without a primary key no row can be identified uniquely: duplicates creep in, and updates or deletes may hit "
        "several rows.",
    "加上主鍵欄位(例如自動遞增的 id),或把能唯一識別資料的欄位設為主鍵。":
        "Add a primary key column (such as an auto-increment id), or make the column that identifies a row the "
        "primary key.",
    # 程式碼衛生(analyzers/hygiene.py、analyzers/ci_checks.py)
    "{} 個程式檔裡沒有任何一個像是測試檔(tests 資料夾、test_*.py、*.spec.ts、*_test.go 等)。":
        "None of the {0} code files looks like a test (a tests folder, test_*.py, *.spec.ts, *_test.go and so on).",
    "沒有自動測試時,每次修改都只能靠人工確認,既有功能被改壞也不會馬上發現。":
        "Without automated tests every change has to be checked by hand, and breaking an existing feature goes unnoticed.",
    "先替最核心、最常修改的模組補上測試。如果測試放在別的地方,可以忽略這一項並標記為接受風險。":
        "Start with tests for the most central, most often changed modules. If the tests live elsewhere, ignore this "
        "and mark it as an accepted risk.",
    "找不到 GitHub Actions、GitLab CI、Jenkins、Azure Pipelines 等設定檔。":
        "No GitHub Actions, GitLab CI, Jenkins, Azure Pipelines or similar configuration was found.",
    "沒有 CI 時,每次修改有沒有通過測試與檢查,只能靠每個人自己記得去跑。":
        "Without CI, whether a change passes the tests and checks depends on everyone remembering to run them.",
    "加上一個每次推送就跑測試與檢查的流程。這套工具的 docs/ci 有可以直接用的範本。":
        "Add a pipeline that runs tests and checks on every push. This tool's docs/ci folder has ready-made templates.",
    # 分層(analyzers/more_checks.py)
    "{}(依資料夾名稱推測是{})匯入了 {}({})。一般的分層是上層用下層,不是反過來。":
        "{0} (guessed from its folder to be the {1}) imports {2} (the {3}). Normally upper layers use lower ones, not "
        "the other way round.",
    "底層開始依賴上層之後,兩層就拆不開了:改畫面可能弄壞資料存取,底層也沒辦法單獨測試或重複使用。":
        "Once a lower layer depends on an upper one, the two cannot be separated: changing the UI may break data "
        "access, and the lower layer can no longer be tested or reused on its own.",
    "把共用的部分搬到底層或獨立的模組;或把依賴的方向反過來(由上層把需要的東西傳進來)。如果這個專案的分層不是照資料夾名稱,停用這條規則。":
        "Move the shared part to the lower layer or a separate module, or reverse the dependency (the upper layer "
        "passes in what is needed). If this project's layers do not follow folder names, disable this rule.",
})

# 第 36 代(R9-1):多語言樣式規則(analyzers/patterns.py)、設定與部署檔(config_checks.py、infra_checks.py)、
# 資料流(dataflow/taint_lite.py)與其他內建檢查的說明、風險、建議。英文裡的 { } 要寫成 {{ }}(會經過 format)。
PARAGRAPHS.update({
    # patterns.py
    "查詢字串是用變數拼出來的。只要其中一個值來自使用者,對方就能改寫查詢,讀出或刪除資料(SQL 注入)。":
        "The query string is built from variables. If any of the values comes from a user, they can rewrite the "
        "query and read or delete data (SQL injection).",
    "改用參數化查詢(prepared statement),把值當成參數傳入。":
        "Use a parameterized query (prepared statement) and pass the values as parameters.",
    "指令是用變數拼出來的;值如果來自外部,對方可以夾帶其他指令在伺服器上執行。":
        "The command is built from variables; if a value comes from outside, an attacker can smuggle in other "
        "commands and run them on the server.",
    "用參數陣列的方式啟動程式,不要經過 shell;或用白名單檢查輸入。":
        "Start the program with an argument array instead of going through a shell, or check the input against an "
        "allow list.",
    "把字串當成程式執行、或載入由外部決定的檔案,等於讓對方執行任意程式。":
        "Running a string as code, or loading a file chosen from outside, lets an attacker run any code they like.",
    "不要對外部資料做動態執行;需要解析資料時用資料格式的解析器。":
        "Never execute external data dynamically; to read data, use a parser for that data format.",
    "這種反序列化方式會依資料內容建立任意物件,資料來自外部時可以被用來執行程式。":
        "This kind of deserialisation builds arbitrary objects from the data; when the data comes from outside it "
        "can be used to run code.",
    "外部資料改用 JSON;必須用時限制可以還原的型別。":
        "Use JSON for external data; if you must keep this format, restrict the types that can be restored.",
    "MD5、SHA-1、DES、RC4、ECB 模式都已經可以被實際破解,不能用來保護密碼或簽章。":
        "MD5, SHA-1, DES, RC4 and ECB mode can all be broken in practice and must not protect passwords or "
        "signatures.",
    "雜湊改用 SHA-256 以上;密碼用 bcrypt、scrypt 或 Argon2;加密用 AES-GCM。":
        "Use SHA-256 or stronger for hashing, bcrypt, scrypt or Argon2 for passwords, and AES-GCM for encryption.",
    "不驗證憑證時,連線可以被中間人攔截與竄改,HTTPS 形同虛設。":
        "Without certificate verification a man in the middle can read and alter the connection, so HTTPS gives no "
        "protection.",
    "保留預設的憑證驗證;內部憑證請把它加進信任清單,不要整個關掉。":
        "Keep the default certificate verification; for an internal certificate, add it to the trust store instead "
        "of turning verification off.",
    "這個函式不檢查目的緩衝區的大小,輸入過長時會寫到緩衝區外面,造成當機或被用來執行程式。":
        "This function does not check the size of the destination buffer; input that is too long is written past "
        "the buffer, which crashes the program or can be used to run code.",
    "改用有長度限制的版本(fgets、strncpy、snprintf),或改用 std::string。":
        "Use a length-limited version (fgets, strncpy, snprintf), or use std::string.",
    "一般亂數可以被預測,拿來產生權杖、密碼或金鑰等於可以被猜到。":
        "Ordinary random numbers can be predicted, so tokens, passwords or keys made from them can be guessed.",
    "改用密碼學等級的亂數來源(SecureRandom、crypto.randomBytes、crypto/rand)。":
        "Use a cryptographically secure random source (SecureRandom, crypto.randomBytes, crypto/rand).",
    "這個設定會放寬瀏覽器或伺服器的保護,讓其他網站可以存取資料、或讓權杖更容易被偷走。":
        "This setting loosens browser or server protection, letting other sites access data or making tokens "
        "easier to steal.",
    "只允許需要的來源;Cookie 加上 HttpOnly 與 Secure;權杖一定要驗證簽章。":
        "Allow only the origins you need; mark cookies HttpOnly and Secure; always verify token signatures.",
    "除錯模式與完整的錯誤訊息會把內部路徑、設定與堆疊洩漏給使用者。":
        "Debug mode and full error messages leak internal paths, settings and stack traces to users.",
    "上線的設定關閉除錯模式;錯誤細節寫進日誌,不要回傳給使用者。":
        "Turn debug mode off in production settings; write error details to the log instead of returning them to "
        "users.",
    "所有人都能寫入的檔案可以被換成別的程式;刪除路徑用的變數是空的時候,會刪到上一層甚至整個磁碟。":
        "A file anyone can write can be replaced with another program; when the variable in a delete path is empty, "
        "the delete reaches the parent folder or even the whole disk.",
    "權限只給需要的人(例如 755、640);刪除前先確認變數有值(${VAR:?}),或用 set -u。":
        "Grant permissions only to those who need them (for example 755, 640); before deleting, make sure the "
        "variable is set (${{VAR:?}}), or use set -u.",
    # config_checks.py
    "沒有版本或用 latest 時,每次建置可能拿到不同的映像檔,行為無法重現,也可能突然帶進漏洞。":
        "Without a version, or with latest, each build may get a different image: behaviour cannot be reproduced and "
        "a vulnerability may suddenly slip in.",
    "指定明確的版本標籤,最好再加上摘要(@sha256:…)。":
        "Pin an explicit version tag, ideally with a digest as well (@sha256:…).",
    "下載來源被竄改時,惡意指令稿會直接在建置過程中執行。":
        "If the download source is tampered with, a malicious script runs right inside the build.",
    "先下載、驗證雜湊值,再執行;或改用套件管理工具安裝。":
        "Download first, verify the hash, then run it; or install with a package manager instead.",
    "ADD 不會驗證下載的內容,也會讓映像檔多一層無法快取的資料。":
        "ADD does not verify what it downloads and adds an image layer that cannot be cached.",
    "改用 RUN curl 並驗證雜湊值,或在建置前先把檔案準備好再 COPY。":
        "Use RUN curl and verify the hash, or prepare the file before the build and COPY it.",
    "ENV 與 ARG 的值會留在映像檔的歷史紀錄裡,拿到映像檔的人都看得到。":
        "ENV and ARG values stay in the image history, where anyone who gets the image can read them.",
    "執行時才用環境變數或密碼管理服務注入,不要寫進映像檔。":
        "Inject it at run time with an environment variable or a secrets manager; do not bake it into the image.",
    "複製進去的檔案會留在映像檔的某一層,之後的步驟刪掉也還拿得出來;拿到映像檔的人就拿到這些密碼。":
        "A copied file stays in one of the image layers and can still be extracted even if a later step deletes it; "
        "anyone who gets the image gets these secrets.",
    "不要複製;建置時需要的用 --mount=type=secret,執行時需要的用環境變數或密碼管理服務。並把這些檔案加進 .dockerignore。":
        "Do not copy it: use --mount=type=secret for what the build needs and environment variables or a secrets "
        "manager for what the container needs at run time. Also add these files to .dockerignore.",
    "特權容器幾乎等於主機上的 root,容器被入侵就等於主機被入侵。":
        "A privileged container is almost root on the host: if the container is compromised, so is the host.",
    "移除 privileged;只用 cap_add 加上真正需要的權限。":
        "Remove privileged; add only the capabilities you really need with cap_add.",
    "能存取 Docker socket 的容器可以啟動任何容器、掛載主機的任何目錄。":
        "A container with access to the Docker socket can start any container and mount any folder of the host.",
    "不要掛載;真的需要時改用唯讀的代理並限制可用的 API。":
        "Do not mount it; if you really need it, use a read-only proxy and limit the APIs it exposes.",
    "容器可以直接存取主機上所有只對本機開放的服務。":
        "The container can reach every service on the host that is meant to be local only.",
    "改用自訂網路並只開放需要的連接埠。":
        "Use a custom network and expose only the ports you need.",
    "沒有指定 127.0.0.1 時,這個連接埠會開在主機的每一個網路介面;主機有對外的位址時,資料庫就直接暴露在外。":
        "Without 127.0.0.1 the port opens on every network interface of the host; if the host has a public address, "
        "the database is exposed directly.",
    "只給其他容器用的話不需要 ports(同一個網路裡用服務名稱就連得到);要從主機連就寫成 \"127.0.0.1:5432:5432\"。":
        "If only other containers use it, you do not need ports (they reach it by service name on the same network); "
        "to connect from the host, write \"127.0.0.1:5432:5432\".",
    "這個檔案通常會進版本控制,看得到檔案的人都拿得到密碼。":
        "This file usually goes into version control, so anyone who can see it gets the password.",
    "改成 ${變數} 由 .env(不要提交)或執行環境提供,或用 secrets:。":
        "Use ${{VARIABLE}} supplied by .env (not committed) or by the runtime environment, or use secrets:.",
    "特權容器可以存取節點上的裝置與核心功能,被入侵就等於節點被入侵。":
        "A privileged container can reach the node's devices and kernel features: if it is compromised, so is the "
        "node.",
    "設定 privileged: false,只加上需要的 capabilities。":
        "Set privileged: false and add only the capabilities you need.",
    "Pod 可以看到並影響節點上的其他行程與網路流量。":
        "The pod can see and affect other processes and network traffic on the node.",
    "移除 hostNetwork、hostPID、hostIPC。": "Remove hostNetwork, hostPID and hostIPC.",
    "以 root 執行的容器一旦被入侵,攻擊者更容易跳出容器。":
        "Once a container running as root is compromised, the attacker can break out of it more easily.",
    "設定 runAsNonRoot: true 與 allowPrivilegeEscalation: false。":
        "Set runAsNonRoot: true and allowPrivilegeEscalation: false.",
    "重新部署時可能拿到不同的映像檔,無法確定線上跑的是哪一版。":
        "A redeploy may get a different image, so you cannot be sure which version is running in production.",
    "指定明確的版本標籤。": "Pin an explicit version tag.",
    "Pod 可以讀寫節點上的檔案;掛到 /、/etc、/var/run 這類路徑時,等於拿到整個節點。Pod 換到別的節點時資料也不會跟著走。":
        "The pod can read and write files on the node; mounting paths such as /, /etc or /var/run hands over the "
        "whole node. The data also does not follow the pod when it moves to another node.",
    "改用 PersistentVolumeClaim、configMap 或 emptyDir。": "Use a PersistentVolumeClaim, configMap or emptyDir instead.",
    "這個 action 的作者(或入侵它的人)隨時可以改掉內容,並拿到這個流程的權杖與密碼。":
        "The author of this action (or whoever compromises it) can change it at any time and get this workflow's "
        "tokens and secrets.",
    "鎖定到版本標籤,第三方的 action 最好鎖到完整的 commit SHA。":
        "Pin it to a version tag; for third-party actions, preferably pin the full commit SHA.",
    "議題標題、PR 內容、分支名稱都可以由外部的人填寫;直接放進 run 會被當成指令執行。":
        "Issue titles, PR text and branch names can be written by outsiders; placed directly in run they are "
        "executed as commands.",
    "先放進 env 變數,再在指令裡用 \"$VAR\" 引用。":
        "Put it in an env variable first, then reference it as \"$VAR\" in the command.",
    "任何一個步驟被入侵,都可以改程式碼、發佈版本或改設定。":
        "If any step is compromised, it can change the code, publish a release or change settings.",
    "只列出需要的權限,其餘設為 read。": "List only the permissions you need and set the rest to read.",
    "任何人都可以連到這個連接埠;如果是資料庫或管理介面,很快就會被掃到。":
        "Anyone can connect to this port; if it is a database or an admin interface, scanners will find it quickly.",
    "把來源限制在需要的網段。": "Restrict the source to the network ranges you need.",
    "儲存桶或資料庫公開之後,裡面的資料任何人都拿得到。":
        "Once a bucket or database is public, anyone can get the data in it.",
    "改成私有,需要對外時用有期限的簽章網址或經過閘道。":
        "Make it private; when it must be reachable from outside, use expiring signed URLs or go through a gateway.",
    "磁碟、快照或連線沒有加密時,備份或流量被取得就等於資料外洩。":
        "When disks, snapshots or connections are not encrypted, anyone who gets a backup or the traffic gets the data.",
    "啟用加密。": "Turn on encryption.",
    "Action 是 * 的政策等於管理員;拿到這個身分的程式或人可以做任何事,包含刪除資料與建立新的管理員。":
        "A policy with Action * is an administrator: any program or person with this identity can do anything, "
        "including deleting data and creating new administrators.",
    "只列出真正需要的動作,並把 Resource 限制在需要的資源。":
        "List only the actions you really need and limit Resource to the resources you need.",
    "這個檔案與狀態檔都會保存這個值;進了版本控制就等於公開。":
        "This file and the state file both keep the value; once in version control it is effectively public.",
    "改用變數(標成 sensitive)並從環境變數或密碼管理服務提供。":
        "Use a variable (marked sensitive) supplied from an environment variable or a secrets manager.",
    "Dockerfile 沒有用 USER 切換到一般使用者。": "The Dockerfile does not switch to a normal user with USER.",
    "程式有漏洞時,攻擊者在容器裡直接就是 root,更容易跳出容器或破壞掛載的資料。":
        "If the program has a vulnerability, the attacker is root inside the container straight away and can more "
        "easily break out or damage mounted data.",
    "建立一般使用者並在最後加上 USER。": "Create a normal user and add USER at the end.",
    "找不到 resources.limits。": "No resources.limits found.",
    "一個容器失控就可以吃光節點的 CPU 與記憶體,拖垮同一個節點上的其他服務。":
        "One runaway container can use up the node's CPU and memory and drag down other services on the same node.",
    "替每個容器設定 requests 與 limits。": "Set requests and limits for every container.",
    "流程用 pull_request_target 觸發,又簽出了 PR 作者的程式碼。":
        "The workflow is triggered by pull_request_target and also checks out the PR author's code.",
    "pull_request_target 帶有儲存庫的密碼與寫入權限;執行外部 PR 的程式碼等於把這些交給任何開 PR 的人。":
        "pull_request_target carries the repository's secrets and write permission; running code from an outside PR "
        "hands them to anyone who opens a PR.",
    "改用 pull_request 觸發;必須用 pull_request_target 時不要簽出或執行 PR 的程式碼。":
        "Trigger on pull_request instead; if you must use pull_request_target, do not check out or run the PR's code.",
    "這個檔案有 {} 個看起來是密碼或金鑰的設定(內容已遮罩)。":
        "This file has {0} setting(s) that look like a password or key (values masked).",
    ".env 很容易被一起提交到版本控制、打包進映像檔或複製給別人,裡面的密碼就跟著外洩。":
        ".env files are easily committed to version control, packed into images or copied to others, leaking the "
        "passwords inside.",
    "把 .env 加進 .gitignore,只提交不含真實值的 .env.example;已經提交過的密碼要更換。":
        "Add .env to .gitignore and commit only a .env.example without real values; change any password that was "
        "already committed.",
    "第 {} 行:{} 的值直接寫在資源檔裡。": "Line {0}: the value of {1} is written directly in the manifest.",
    "資源檔會進版本控制,能讀這個 Deployment 的人(kubectl describe)也都看得到這個值。":
        "Manifests go into version control, and anyone who can read this Deployment (kubectl describe) can see "
        "the value.",
    "把值放進 Secret,這裡改用 valueFrom.secretKeyRef。":
        "Put the value in a Secret and use valueFrom.secretKeyRef here.",
    # infra_checks.py
    "特權模式、root、共用節點網路的容器被攻破時,攻擊者可以控制整台節點。":
        "When a privileged, root or host-network container is compromised, the attacker can control the whole node.",
    "values.yaml 裡改成 privileged: false、runAsNonRoot: true,不要 hostNetwork。":
        "In values.yaml set privileged: false and runAsNonRoot: true, and do not use hostNetwork.",
    "每次部署可能拿到不同的映像檔,出問題時也不知道跑的是哪一版。":
        "Each deploy may get a different image, and when something goes wrong you do not know which version ran.",
    "tag 寫明確的版本,最好再加上摘要(@sha256:…)。":
        "Set tag to an explicit version, ideally with a digest as well (@sha256:…).",
    "變數裡有空白、分號或反引號時,shell 會把它當成另一個指令。":
        "When the variable contains spaces, semicolons or backticks, the shell treats them as another command.",
    "改用專用的模組;非用 shell 不可時加上 | quote。":
        "Use a dedicated module; if you must use shell, add | quote.",
    "下載或呼叫 API 時不驗證憑證,中間人可以換掉內容。":
        "Downloads and API calls do not verify certificates, so a man in the middle can swap the content.",
    "拿掉 validate_certs: no;內部憑證請加進信任清單。":
        "Remove validate_certs: no; add internal certificates to the trust store.",
    "任何帳號都能改這個檔案,包括換成惡意的程式或設定。":
        "Any account can change this file, including replacing it with a malicious program or setting.",
    "改成 0644、0640、0755 這類只有擁有者能寫的權限。":
        "Use permissions such as 0644, 0640 or 0755 where only the owner can write.",
    "執行紀錄(包括 CI 的紀錄)會印出密碼。": "The run log (including the CI log) prints the password.",  # argus: ignore[PX-LOG-PY] 翻譯表的文字,不是寫日誌
    "這個工作加上 no_log: true。": "Add no_log: true to this task.",
    "訪客可以看到資料夾裡所有檔案的名稱,包括備份與設定檔。":
        "Visitors can see the names of every file in the folder, including backups and config files.",
    "拿掉 autoindex on,或只在需要的 location 打開。":
        "Remove autoindex on, or turn it on only in the location that needs it.",
    "SSLv3、TLS 1.0、1.1 有已知的弱點,瀏覽器也已經不支援。":
        "SSLv3, TLS 1.0 and 1.1 have known weaknesses, and browsers no longer support them.",
    "只留 ssl_protocols TLSv1.2 TLSv1.3;": "Keep only ssl_protocols TLSv1.2 TLSv1.3;",
    "location /static 沒有結尾的 /,搭配 alias /srv/static/;時,/static../ 會對到 /srv/,可以讀到網站以外的檔案。":
        "With location /static (no trailing /) and alias /srv/static/;, /static../ maps to /srv/ and can read files "
        "outside the site.",
    "location 與 alias 兩邊都加上結尾的 /,或改用 root。":
        "Add a trailing / to both location and alias, or use root instead.",
    "任何網站都能用使用者的瀏覽器讀這個服務的回應。":
        "Any website can use the user's browser to read this service's responses.",
    "只允許需要的來源。": "Allow only the origins you need.",
    "所有人都能讀(或寫)這個儲存桶裡的檔案。": "Everyone can read (or write) the files in this bucket.",
    "拿掉 PublicRead,打開 PublicAccessBlockConfiguration。":
        "Remove PublicRead and turn on PublicAccessBlockConfiguration.",
    "全世界的掃描程式都會嘗試登入或攻擊這些服務。":
        "Scanners from all over the world will try to log in to or attack these services.",
    "只允許公司的網段或跳板機;資料庫放在私有子網路。":
        "Allow only the company network or a jump host; put databases in a private subnet.",
    "資料庫暴露在網際網路上,或磁碟被拿走時資料是明文。":
        "The database is exposed to the internet, or its data is plain text if the disk is taken.",
    "拿到這個角色的人可以對帳號裡的所有資源做任何事。":
        "Whoever gets this role can do anything to every resource in the account.",
    "只列需要的動作與資源。": "List only the actions and resources you need.",
    "開 PR 的人可以把標題或分支名稱取成一段指令,CI 會在有密碼的環境裡執行它。":
        "Whoever opens a PR can make its title or branch name a command, and CI runs it in an environment that has "
        "secrets.",
    "先放進環境變數,指令裡用加了引號的 \"$VAR\";或只允許英數字的分支名稱。":
        "Put it in an environment variable first and use the quoted \"$VAR\" in the command, or allow only "
        "alphanumeric branch names.",
    "下載來源被竄改時,惡意指令稿會在有密碼的 CI 環境裡執行。":
        "If the download source is tampered with, a malicious script runs in a CI environment that has secrets.",
    "先下載、驗證雜湊值,再執行;或用固定版本的映像檔。":
        "Download first, verify the hash, then run it; or use an image with a pinned version.",
    "每次建置可能拿到不同的映像檔,結果無法重現,也可能突然帶進被竄改的版本。":
        "Each build may get a different image: results cannot be reproduced and a tampered version may suddenly "
        "slip in.",
    "寫明確的版本標籤,最好再加上摘要(@sha256:…)。":
        "Write an explicit version tag, ideally with a digest as well (@sha256:…).",
    "SAST、相依套件或密碼掃描的工作設成 allow_failure / continueOnError,找到問題也不會擋下合併。":
        "The SAST, dependency or secret-scanning job is set to allow_failure / continueOnError, so a finding does "
        "not block the merge.",
    "拿掉 allow_failure;真的要先觀察時,寫明期限。":
        "Remove allow_failure; if you really want to observe first, write down a deadline.",
    "儲存體或資料庫可以從網際網路直接存取,設定錯一個權限就是資料外洩。":
        "The storage or database is reachable straight from the internet; one wrong permission means a data leak.",
    "改成 false,改用私人端點(private endpoint)。": "Set it to false and use a private endpoint instead.",
    "TLS 1.0、1.1 有已知的弱點。": "TLS 1.0 and 1.1 have known weaknesses.",
    "min_tls_version 設成 TLS1_2。": "Set min_tls_version to TLS1_2.",
    "全世界的掃描程式都會嘗試登入。": "Scanners from all over the world will try to log in.",
    "來源改成公司的網段,或改用 Azure Bastion。": "Restrict the source to the company network, or use Azure Bastion.",
    "沒有加密的連線可以被看到與竄改。": "Unencrypted connections can be read and altered.",
    "allUsers、allAuthenticatedUsers 等於任何人(或任何 Google 帳號)都能存取。":
        "allUsers and allAuthenticatedUsers mean anyone (or any Google account) can access it.",
    "改成指定的帳號或群組。": "Grant it to specific accounts or groups instead.",
    "source_ranges 改成公司的網段,或改用 IAP 轉送。":
        "Restrict source_ranges to the company network, or use IAP forwarding.",
    "資料庫暴露在網際網路上。": "The database is exposed to the internet.",
    "authorized_networks 只放需要的網段,或改用私人 IP。":
        "Put only the networks you need in authorized_networks, or use a private IP.",
    "資料庫的連線內容可以被看到與竄改。": "Database connections can be read and altered.",
    "require_ssl = true(或 ssl_mode = \"ENCRYPTED_ONLY\")。": "Set require_ssl = true (or ssl_mode = \"ENCRYPTED_ONLY\").",
    "改成 Options -Indexes。": "Use Options -Indexes.",
    "SSLv3、TLS 1.0、1.1 有已知的弱點。": "SSLv3, TLS 1.0 and 1.1 have known weaknesses.",
    "<Directory /> 設成 Require all granted,網站可以讀到伺服器上任何檔案。":
        "<Directory /> is set to Require all granted, so the site can read any file on the server.",
    "根目錄設成 Require all denied,只對網站的資料夾開放。":
        "Set the root to Require all denied and open only the site's folder.",
    "容器裡任何帳號都能改這些檔案,包括換掉程式。":
        "Any account in the container can change these files, including replacing the program.",
    "改成 755 或 644,並用 COPY --chown 指定擁有者。": "Use 755 or 644 and set the owner with COPY --chown.",
    "下載的套件或指令稿可以被中間人換掉,壞掉的東西會被做進映像檔。":
        "A man in the middle can swap downloaded packages or scripts, and the bad files are built into the image.",
    "拿掉 -k、--insecure、--no-check-certificate、--trusted-host;內部憑證請加進信任清單。":
        "Remove -k, --insecure, --no-check-certificate and --trusted-host; add internal certificates to the trust "
        "store.",
    "這個環境變數會讓容器裡所有的 HTTPS 連線都不驗證憑證。":
        "This environment variable makes every HTTPS connection in the container skip certificate verification.",
    "拿掉 NODE_TLS_REJECT_UNAUTHORIZED=0 / PYTHONHTTPSVERIFY=0。":
        "Remove NODE_TLS_REJECT_UNAUTHORIZED=0 / PYTHONHTTPSVERIFY=0.",
    "SYS_ADMIN、ALL 幾乎等於 root;容器被攻破時可以逃到主機上。":
        "SYS_ADMIN and ALL are almost root; a compromised container can escape to the host.",
    "拿掉 cap_add 裡的這些權限。": "Remove these capabilities from cap_add.",
    "seccomp、AppArmor 設成 unconfined 時,容器可以呼叫所有的系統呼叫。":
        "With seccomp or AppArmor set to unconfined, the container can make every system call.",
    "拿掉 security_opt 裡的 unconfined。": "Remove unconfined from security_opt.",
    "照規格產生的用戶端與文件都會走沒有加密的連線,權杖與資料可以被看到。":
        "Clients and docs generated from the spec use an unencrypted connection, so tokens and data can be read.",
    "servers 的網址改成 https://(本機的 localhost 不算)。":
        "Change the servers URLs to https:// (localhost does not count).",
    "沒有 securitySchemes(或 securityDefinitions),看不出這些端點要怎麼驗證,也可能真的都沒有驗證。":
        "There are no securitySchemes (or securityDefinitions), so it is unclear how these endpoints authenticate, "
        "and they may really have none.",
    "在 components.securitySchemes 定義驗證方式,並用 security 套到全部或各個端點。":
        "Define authentication in components.securitySchemes and apply it with security to all or each endpoint.",
    "post / put / patch / delete 寫了 security: [],任何人都能呼叫。":
        "A post / put / patch / delete operation has security: [], so anyone can call it.",
    "確認這個端點真的要公開;不是的話拿掉 security: []。":
        "Make sure this endpoint is really meant to be public; if not, remove security: [].",
    "網址會被記在伺服器、代理與瀏覽器的紀錄裡,金鑰跟著外洩。":
        "URLs are recorded in server, proxy and browser logs, leaking the key with them.",
    "改成放在標頭(in: header)。": "Send it in a header (in: header) instead.",
    "allowBlobPublicAccess 打開時,容器設成公開就能被任何人下載。":
        "With allowBlobPublicAccess on, any container set to public can be downloaded by anyone.",
    "沒有強制 HTTPS,傳輸的資料與金鑰可以被看到與竄改。":
        "HTTPS is not enforced, so data and keys in transit can be read and altered.",
    "minimumTlsVersion: 'TLS1_2'(或 minTlsVersion: '1.2')。":
        "Set minimumTlsVersion: 'TLS1_2' (or minTlsVersion: '1.2').",
    "0.0.0.0–255.255.255.255,或 SSH / RDP 對 * / Internet 開放,全世界的掃描程式都會嘗試登入。":
        "With 0.0.0.0–255.255.255.255, or SSH / RDP open to * / Internet, scanners from all over the world will try "
        "to log in.",
    "只放需要的網段;管理用的連線改用 Bastion 或 VPN。":
        "Allow only the networks you need; use Bastion or a VPN for admin connections.",
    "預設值會跟著範本進版本控制,部署時沒有另外給就用這個值。":
        "The default value goes into version control with the template and is used whenever a deploy does not "
        "supply another.",
    "拿掉預設值,加上 @secure(),部署時從 Key Vault 讀。":
        "Remove the default, add @secure(), and read it from Key Vault at deploy time.",
    "SYS_ADMIN、NET_ADMIN、ALL 幾乎等於 root,容器被攻破時可以逃到節點上。":
        "SYS_ADMIN, NET_ADMIN and ALL are almost root; a compromised container can escape to the node.",
    "拿掉這些 capabilities,需要的話只加最小的那一個。":
        "Remove these capabilities; if you need one, add only the smallest.",
    "沒有 allowPrivilegeEscalation: false 時,容器裡的程式可以透過 setuid 取得更高的權限。":
        "Without allowPrivilegeEscalation: false, a program in the container can gain higher privileges through "
        "setuid.",
    "securityContext 加上 allowPrivilegeEscalation: false。": "Add allowPrivilegeEscalation: false to securityContext.",
    "PubliclyAccessible: false、StorageEncrypted: true。": "Set PubliclyAccessible: false and StorageEncrypted: true.",
    "https_only = true。": "Set https_only = true.",
    "allowBlobPublicAccess: false。": "Set allowBlobPublicAccess: false.",
    "supportsHttpsTrafficOnly: true / httpsOnly: true。": "Set supportsHttpsTrafficOnly: true / httpsOnly: true.",
    # dataflow/taint_lite.py
    "使用者可以改寫查詢,讀出、修改或刪除資料(SQL 注入)。":
        "A user can rewrite the query and read, change or delete data (SQL injection).",
    "改用參數化查詢(? 或 $1 佔位符,值另外傳)。":
        "Use a parameterized query (? or $1 placeholders, with the values passed separately).",
    "使用者可以夾帶其他指令,在伺服器上執行任意程式。":
        "A user can smuggle in other commands and run any program on the server.",
    "用參數陣列啟動程式、不經過 shell;或用白名單檢查輸入。":
        "Start the program with an argument array, not through a shell, or check the input against an allow list.",
    "使用者給的字串會被當成程式執行,等於讓對方在伺服器或瀏覽器上執行任意程式。":
        "A string from the user is run as code, letting them run any code on the server or in the browser.",
    "不要對外部資料做 eval;需要時用 JSON 解析。": "Never eval external data; parse it as JSON when you need to.",
    "使用者可以插入 <script>,在別人的瀏覽器上執行(XSS)。":
        "A user can insert a <script> that runs in other people's browsers (XSS).",
    "輸出前依位置跳脫(HTML、屬性、網址),或用會自動跳脫的樣板。":
        "Escape output for where it goes (HTML, attribute, URL), or use a template that escapes automatically.",
    "使用者可以用 ../ 讀到或寫到其他檔案(路徑穿越)。":
        "A user can use ../ to read or write other files (path traversal).",
    "只取檔名(basename)、限制在固定的資料夾,並確認解析後的路徑還在裡面。":
        "Take only the file name (basename), restrict it to a fixed folder, and check that the resolved path is "
        "still inside it.",
    "使用者可以讓伺服器去連內部網路的服務或雲端的中繼資料位址(SSRF)。":
        "A user can make the server connect to internal services or the cloud metadata address (SSRF).",
    "只允許白名單裡的網域,並擋掉內部網段。": "Allow only domains on an allow list and block internal network ranges.",
    "使用者可以做出看起來是你的網站、卻轉到釣魚網站的連結。":
        "A user can make a link that looks like your site but redirects to a phishing site.",
    "只允許站內的相對路徑,或白名單裡的網址。": "Allow only relative paths within the site, or URLs on an allow list.",
    "輸入裡的 %s、%n 會被當成格式:可以讀出記憶體的內容,%n 甚至能寫入記憶體。":
        "%s and %n in the input are treated as format directives: they can read memory, and %n can even write to it.",
    "格式一律寫死:printf(\"%s\", input),不要 printf(input)。":
        "Always hard-code the format: printf(\"%s\", input), never printf(input).",
    # hygiene.py、more_tools.py(mypy)、scan.py
    "第 {} 行有 <<<<<<< 標記,共 {} 處衝突沒有解完。":
        "Line {0} has a <<<<<<< marker; {1} conflict(s) are still unresolved.",
    "這個檔案現在無法正常編譯或執行;衝突的兩邊程式碼也可能都被保留,造成重複的邏輯。":
        "The file cannot compile or run as it is; both sides of the conflict may also be kept, duplicating logic.",
    "解完衝突並移除 <<<<<<<、=======、>>>>>>> 三種標記。":
        "Resolve the conflicts and remove all three kinds of markers: <<<<<<<, ======= and >>>>>>>.",
    "這個檔案包含 DROP 或 TRUNCATE。": "This file contains DROP or TRUNCATE.",
    "在錯的環境執行會直接遺失資料。": "Running it in the wrong environment loses data immediately.",
    "確認這個檔案只會在預期的環境執行,並先備份。":
        "Make sure this file runs only in the intended environment, and back up first.",
    "型別對不上時,執行到這裡可能拋出 TypeError 或 AttributeError。":
        "When the types do not match, this line may raise TypeError or AttributeError at run time.",
    "修正型別,或補上處理 None 與其他型別的分支。": "Fix the types, or add branches that handle None and the other types.",
    "語法錯誤的檔案在執行或匯入時會直接失敗。": "A file with a syntax error fails as soon as it is run or imported.",
    "修正語法錯誤。": "Fix the syntax error.",
})

# 門檻規則的說明(findings/gate.describe 組出來的四種,加上不計入的提醒)。
# 這幾句是分段組出來的,程式裡沒有完整的一句:測試把每一種設定都組一次,確認英文裡沒有中文。
POLICY: dict[str, str] = {
    "失敗條件:{};所有問題都計入。": "Fails when: {0}. All findings count.",
    "失敗條件:{},或健康分數低於 {};所有問題都計入。": "Fails when: {0}, or the health score is below {1}. All findings count.",
    "失敗條件:{};只計入「已確認」與「很可能」的問題。": "Fails when: {0}. Only confirmed and likely findings count.",
    "失敗條件:{},或健康分數低於 {};只計入「已確認」與「很可能」的問題。":
        "Fails when: {0}, or the health score is below {1}. Only confirmed and likely findings count.",
    "另有 {} 個「需要人看」的問題沒有計入分數與門檻。":
        "Another {0} finding(s) that need a human look were not counted in the score or the gate.",
}
POLICY_PARTS: dict[str, str] = {
    "這次新增了嚴重問題": "new critical findings in this scan",
    "只要還有嚴重問題": "any critical finding is still open",
    "這次新增了嚴重或高風險問題": "new critical or high-risk findings in this scan",
}
