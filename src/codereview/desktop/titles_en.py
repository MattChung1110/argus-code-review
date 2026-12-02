"""檢測發現的標題的英文:先做最常出現的規則(依四個真實專案的統計,這幾條佔規則引擎標題的九成以上)。

鍵是程式裡產生標題的原句樣板(值寫成 {},一個字都不能差;測試會核對它真的出現在程式裡),值是英文,
{0}、{1}… 指第幾個值。AI 寫的標題是自由文字,不在這裡;比對不到的標題照原文顯示。
"""
from __future__ import annotations

TITLES: dict[str, str] = {
    "沒有設定 {} 時用寫死的值": "Falls back to a hard-coded value when {0} is not set",
    "沒有設定 {} 時預設成不安全": "Defaults to an unsafe value when {0} is not set",
    "{}() 的 {} 預設是 False": "{0}() has {1} default to False",
    "{}() 收到空的 {} 就通過": "{0}() passes when {1} is empty",
    "沒有用專案自己的 {}()": "Does not use the project's own {0}()",
    "函式 {} 複雜度過高({})": "Function {0} is too complex ({1})",
    "{} 很難讀懂:認知複雜度 {}": "{0} is hard to follow: cognitive complexity {1}",
    "函式 {} 太長({} 行)": "Function {0} is too long ({1} lines)",
    "測試 {} 沒有任何檢查": "Test {0} checks nothing",
    "程式用到找不到定義的資料表 {}": "Code uses a table that is not defined anywhere: {0}",
    "在迴圈裡執行資料庫查詢": "Database query inside a loop",
    "檔案太大({} 行)": "File is too large ({0} lines)",
    "{} 有 {} 個參數": "{0} has {1} parameters",
    "外部輸入未經處理就當成系統指令執行": "External input runs as a system command without checks",
    "樞紐模組:被 {} 個模組依賴": "Hub module: {0} modules depend on it",
    "樞紐模組:依賴 {} 個模組": "Hub module: depends on {0} modules",
    "程式裡的 UPDATE 或 DELETE 沒有 WHERE": "UPDATE or DELETE without WHERE in the code",
    "查詢使用 SELECT *": "Query uses SELECT *",
    "用牆上的時鐘量經過的時間": "Elapsed time measured with the wall clock",
    "型別錯誤:{}": "Type error: {0}",
    "寫死在程式裡的密碼或金鑰": "Password or key hard-coded in the code",
    "私鑰或憑證庫檔案放在專案裡": "Private key or keystore file in the project",
    "工具的登入設定檔裡有帳密或權杖": "Credentials or token in a tool's login config file",
    ".htpasswd 放在專案裡": ".htpasswd file in the project",
    "除以 len({}) 之前沒有檢查 {} 是不是空的": "Divides by len({0}) without checking that {1} is not empty",
    "沒有任何地方用到的{}:{}": "Unused {0}: {1}",
    "匯入了沒有宣告的套件:{}": "Imports an undeclared package: {0}",
    "模組循環依賴": "Circular module dependency",
    "這個正規表示式可能卡死": "This regular expression can hang",
    "重複的程式碼": "Duplicated code",
    "可能把敏感資料寫進日誌": "May write sensitive data to logs",
    "累積了 {} 個 TODO 或 FIXME": "{0} TODO or FIXME notes have piled up",
    "不檢查長度的記憶體操作": "Memory operation without a length check",
    "外部輸入直接當成要連線的網址": "External input used directly as a URL to connect to",
    "外部輸入直接當成檔案路徑": "External input used directly as a file path",
    "套件 {} 沒有鎖定版本": "Package {0} has no pinned version",
    "外鍵 {}.{} 沒有索引": "Foreign key {0}.{1} has no index",
    "用 == 比較帶小數的計算結果": "Floating-point result compared with ==",
    "連線字串含有密碼": "Connection string contains a password",
    "直接把內容寫進 innerHTML": "Content written straight into innerHTML",
    "套件 {} {} 有已知漏洞": "Package {0} {1} has known vulnerabilities",
    "npm 套件 {} 有已知漏洞": "npm package {0} has known vulnerabilities",
    # 第 32 代:示範專案(英文 README 的截圖)看得到、還沒有英文的標題
    "AWS 存取金鑰": "AWS access key",
    "外部輸入未經處理就組進 SQL": "External input built into SQL without checks",
    "{} 沒有設逾時": "{0} has no timeout",
    "開檔沒有指定編碼": "File opened without an explicit encoding",
    "資料表 {} 沒有主鍵": "Table {0} has no primary key",
    "{}的檔案匯入了{}的檔案": "A file in the {0} imports a file in the {1}",
    "專案沒有持續整合(CI)的設定": "The project has no continuous integration (CI) setup",
    "專案裡找不到測試程式": "No tests found in the project",
}

# 標題裡的值本身是中文的(「沒有任何地方用到的{}」的種類)
TITLE_PARTS: dict[str, str] = {
    "函式": "function",
    "類別": "class",
    "介面層": "UI layer",
    "商業邏輯層": "business-logic layer",
    "資料層": "data layer",
}
