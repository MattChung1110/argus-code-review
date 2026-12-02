"""依語言載入的 AI 審查重點(第 2 代)。

做法與清單來自 awesome-skills/code-review-skill(MIT 授權;只採用方法與清單的重點,用自己的話重新寫):
每種語言有自己常見的錯誤,審查時只載入這個檔案的語言那一份(漸進載入),不把每種語言的清單都塞給 AI,
提示比較短,AI 也比較不會分心。

每一份只列這個語言「特有」的地方;通用的(輸入驗證、例外處理、資源釋放)已經寫在固定的審查原則裡。
"""
from __future__ import annotations

from pathlib import PurePosixPath

EXTENSIONS = {".py": "python", ".pyw": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
              ".cjs": "javascript", ".ts": "typescript", ".tsx": "typescript", ".java": "java", ".cs": "csharp",
              ".go": "go", ".php": "php", ".rb": "ruby", ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp",
              ".hpp": "cpp", ".hh": "cpp", ".kt": "kotlin", ".kts": "kotlin", ".swift": "swift", ".rs": "rust",
              ".scala": "scala", ".ex": "elixir", ".exs": "elixir", ".groovy": "groovy", ".gradle": "groovy", ".gvy": "groovy", ".pl": "perl", ".pm": "perl", ".t": "perl", ".lua": "lua", ".dart": "dart"}
REACT_SUFFIXES = (".jsx", ".tsx")

FOCUS = {
    "python": (
        "預設參數用了可變的值(list、dict、set),每次呼叫共用同一個物件",
        "except 抓太廣(except Exception 或空的 except)把真正的錯誤吞掉",
        "迴圈裡的 lambda 或閉包抓到的是迴圈變數最後的值",
        "async 函式裡呼叫了會卡住的同步操作(requests、time.sleep、一般的檔案讀寫)",
        "用 is 比較字串或數字;用 == 比較 None",
        "open、鎖、連線沒有用 with,出錯時沒有釋放",
        "類別層級的可變屬性(list、dict)被所有物件共用",
        "重新丟出例外時沒有用 raise ... from,原本的原因不見了",
        "迴圈裡用 + 串接字串(資料多時很慢,改用 join)",
    ),
    "javascript": (
        "用 == 比較,型別轉換造成意外的結果",
        "Promise 沒有 await 也沒有 catch,錯誤默默消失",
        "在迴圈裡 await,本來可以同時做的事變成一個一個做",
        "this 在回呼函式裡指向的不是預期的物件",
        "直接改動傳進來的物件或陣列(呼叫端的資料跟著變)",
        "innerHTML、eval、new Function 接到外部資料",
        "parseInt 沒有給進位(radix)",
        "一邊走訪陣列一邊修改它",
        "同時發出的請求沒有處理先後順序(舊的回應蓋掉新的;用 AbortController)",
    ),
    "typescript": (
        "用 any 或 as 強制轉型,型別檢查形同虛設",
        "非空斷言(!)用在真的可能是 null 或 undefined 的值",
        "Promise 沒有 await 也沒有 catch,錯誤默默消失",
        "列舉或聯合型別的 switch 少了某些情況,沒有 default 或窮舉檢查",
        "外部輸入(API 回應、JSON.parse)直接當成宣告的型別使用,沒有檢查",
        "用 @ts-ignore 壓掉錯誤(改用 @ts-expect-error 並寫原因)",
        "直接改動傳進來的物件或陣列(呼叫端的資料跟著變)",
        "同時發出的請求沒有處理先後順序(用 AbortController)",
    ),
    "java": (
        "equals 和 hashCode 只覆寫了一個",
        "用 == 比較字串或包裝型別(Integer、Long)",
        "共用的 HashMap、SimpleDateFormat 在多執行緒下使用",
        "串流、連線沒有用 try-with-resources",
        "Optional.get() 沒有先檢查;回傳 null 的集合",
        "catch 之後只印出來,沒有處理也沒有往上丟",
        "Optional 拿來當欄位或參數(只該當回傳值)",
        "還在用 Date、Calendar、SimpleDateFormat",
        "@Transactional 放在 private 方法上(不會生效);在迴圈裡延遲載入造成 N+1 查詢",
        "JPA 實體用 @Data,或 equals、hashCode 不是依 id",
    ),
    "csharp": (
        "async void(例外抓不到),或用 .Result、.Wait() 造成卡死",
        "IDisposable 沒有用 using 釋放",
        "LINQ 查詢被重複列舉,或在迴圈裡查資料庫",
        "可為 null 的參考型別沒有檢查就使用",
        "lock 鎖在 this 或公開的物件上",
        "CancellationToken 沒有一路傳下去",
        "每次請求都 new HttpClient(要用 IHttpClientFactory)",
        "在迴圈裡存取 EF Core 的導覽屬性(N+1);唯讀查詢沒有 AsNoTracking",
        "在 singleton 或背景工作裡直接用 scoped 的服務",
    ),
    "go": (
        "回傳的 error 被忽略(用 _ 接或完全沒接)",
        "goroutine 沒有結束的條件,或沒有用 context 取消,造成洩漏",
        "迴圈變數被 goroutine 或閉包抓住(舊版 Go)",
        "對 nil 的 map 寫入;多個 goroutine 同時讀寫 map",
        "defer 放在迴圈裡,資源要等函式結束才釋放",
        "介面值包了一個 nil 指標,和 nil 比較時不相等",
        "錯誤沒有用 %w 包起來,或同一個錯誤既記錄又回傳",
        "WaitGroup.Add 放在 goroutine 裡面;對已經關閉的 channel 送值",
        "context 存在 struct 裡,或沒有往下傳、沒有 defer cancel()",
    ),
    "php": (
        "認證、金額、狀態判斷用 ==(鬆散比較);比對機密沒有用 hash_equals;in_array 沒有開嚴格模式",
        "SQL 沒有用預備陳述式;動態的欄位或表名沒有白名單",
        "輸出沒有依位置跳脫(HTML、網址、JavaScript)",
        "密碼不是用 password_hash;token 不是用 random_bytes 或 random_int",
        "unserialize 接到外部資料",
        "上傳檔案沒有檢查錯誤碼、大小、實際類型,或用使用者給的檔名存",
        "用 @ 壓掉錯誤,或空的 catch",
        "多步驟的寫入沒有用交易",
    ),
    "ruby": (
        "0、空字串、空陣列在 Ruby 都是真值",
        "Hash.new([]) 或 Array.new(3, []) 共用同一個物件",
        "驚嘆號方法(gsub! 這類)沒有改變時回傳 nil",
        "permit! 或 to_unsafe_h 讓所有參數都能寫入",
        "使用者輸入組進 SQL 字串;排序欄位沒有白名單",
        "find 之前沒有先限定擁有者(IDOR);redirect_to 允許外部網址",
        "Marshal.load 接到外部資料;YAML 沒有用 safe_load",
        "背景工作重試時不是冪等的",
    ),
    # 第 18 代:新加的四種語言
    "elixir": (
        "Code.eval_string、Code.eval_quoted 執行外部字串",
        "String.to_atom 收外部輸入(atom 不會被回收,會耗盡記憶體)",
        "Ecto 的 fragment 或 SQL.query 用 #{} 組 SQL",
        "Phoenix 的 raw/1 把使用者的內容當 HTML 輸出",
        ":erlang.binary_to_term 沒有 [:safe]",
    ),
    "groovy": (
        "Jenkinsfile 的 sh 指令裡直接插入 params、env 或 PR 的標題(別人可以夾帶指令)",
        "Jenkinsfile 把密碼印在建置紀錄裡(沒有用 withCredentials)",
        "「…」.execute() 執行組出來的指令",
        "Eval.me、GroovyShell 執行外部字串",
        "build.gradle 從 http:// 的套件庫下載、或依賴沒有固定版本",
    ),
    "perl": (
        "system、反引號、qx 的指令裡有變數",
        "兩個參數的 open(FH, $file) 可以被當成指令執行(改用三個參數)",
        "eval 字串、s///e 執行外部資料",
        "DBI 的 prepare / do 把變數直接組進 SQL(改用 ? 與 execute 的參數)",
        "沒有 use strict 與 use warnings;taint 模式(-T)沒有打開",
    ),
    "lua": (
        "os.execute、io.popen 的指令是用 .. 組出來的",
        "load、loadstring、dofile 執行外部傳來的字串或檔案",
        "OpenResty 的 ngx.var、ngx.req 參數沒有驗證就組進 SQL 或指令",
        "全域變數(沒有 local)被別的模組意外改掉",
        "math.random 拿來產生權杖",
    ),
    "dart": (
        "setState 在 dispose 之後被呼叫;async 結束時 widget 已經不在(mounted 沒檢查)",
        "BuildContext 跨過 await 之後還在用",
        "權杖或密碼存在 SharedPreferences(沒有加密)",
        "HttpClient 的 badCertificateCallback 一律回傳 true",
        "rawQuery、rawInsert 用字串插值組 SQL",
    ),
    "kotlin": (
        "!! 強制解開可能是 null 的值;lateinit 還沒設定就用",
        "協程在 GlobalScope 啟動、沒有跟著畫面或請求結束而取消;runBlocking 擋住主執行緒",
        "字串樣板($x)組進 SQL 或指令",
        "Android:exported 的元件沒有檢查權限;WebView 開了 JavaScript 又載入外部網址",
        "data class 的 equals 被拿去比較含有可變集合的物件",
    ),
    "swift": (
        "! 強制解開或 try! 在外部資料上",
        "閉包強引用 self 造成記憶體洩漏(沒有 [weak self])",
        "UI 在背景執行緒更新;主執行緒做網路或檔案讀寫",
        "Keychain 以外的地方存權杖或密碼(UserDefaults、檔案)",
        "URLSession 的憑證驗證被改成一律信任",
    ),
    "rust": (
        "unwrap、expect 用在外部資料或可能失敗的 I/O 上",
        "unsafe 區塊的前提沒有寫清楚,或指標可能懸空",
        "整數運算在 release 模式會溢位繞回",
        "Mutex 鎖住時呼叫 await,或兩把鎖取得順序不一致",
        "format! 組進 SQL 或 shell 指令",
    ),
    "scala": (
        "Option.get、head 在可能是空的集合上",
        "Future 沒有處理失敗;在 Future 裡阻塞執行緒池",
        "s 字串插值組進 SQL 或 sys.process 指令",
        "可變的共享狀態在 Actor 或 Future 之間沒有同步",
        "隱含轉換讓型別錯誤靜靜通過",
    ),
    "c": (
        "緩衝區沒有帶著長度傳;用 sprintf、strcpy(改用 snprintf);以為 strncpy 一定補上結尾",
        "count * size 沒有先檢查溢位就拿去 malloc",
        "malloc、fopen、fread 的回傳值沒有檢查",
        "釋放之後指標沒有設成 NULL;錯誤的路徑漏了釋放",
        "未定義行為:有號整數溢位、超出範圍的位移、讀未初始化的值",
        "使用者輸入當成 printf 的格式字串",
        "先 access 檢查再 fopen(TOCTOU);暫存檔沒有用 mkstemp",
    ),
    "cpp": (
        "商業邏輯裡直接 new、delete(改用 unique_ptr 等 RAII)",
        "string_view、span 或回傳的參考指向已經消失的物件",
        "會被帶走的 lambda 用參考捕捉區域變數",
        "shared_ptr 互相指向造成循環(用 weak_ptr 打斷)",
        "多型的參數用傳值(切片);覆寫的函式沒有寫 override",
        "解構函式會丟出例外;規則 0/3/5 沒有遵守",
        "用 std::thread 沒有 join(改用 std::jthread);鎖沒有用 lock_guard",
    ),
}


def language_of(path: str) -> str:
    return EXTENSIONS.get(PurePosixPath(path.replace("\\", "/")).suffix.lower(), "")


REACT = (
    "Hook 放在條件或迴圈裡呼叫",
    "useEffect 的相依清單不完整;訂閱、計時器、請求沒有清掉",
    "在元件裡面定義另一個元件(每次重畫都重建)",
    "用 useEffect 算衍生的狀態(應該在畫的時候算)",
    "React Query 的 queryKey 少了會影響資料的參數",
)


def focus_section(path: str) -> str:
    """這個檔案的語言要特別注意的地方(給 AI 的提示的一段);不認得的語言回傳空字串。.jsx、.tsx 另外附上 React 的重點。"""
    items = FOCUS.get(language_of(path))
    if not items:
        return ""
    if path.lower().endswith(REACT_SUFFIXES):
        items = (*items, *REACT)
    listed = "\n".join(f"- {item}" for item in items)
    return ("這個語言常見、規則不容易看出來的錯誤(只是提醒;確實發生了才回報,沒有就不要硬找):\n" + listed)
