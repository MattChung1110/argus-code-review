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
