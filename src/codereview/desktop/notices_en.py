"""後端給畫面的通知(畫面下方的提示)的英文。

鍵是 backend.py 裡的原句樣板(tools/notice_templates.py 收集:f 字串裡的值寫成 {}),值是英文;
英文裡用 {0}、{1}… 指第幾個值,語序可以和中文不同。新增或改了通知的句子,這裡要跟著補,測試會擋。
放在程式裡(不是 ui/i18n 的 JSON),打包時才會一起帶上。
"""
from __future__ import annotations

from codereview.desktop.report_en import FORMULA as _SCORE_FORMULA_EN
from codereview.findings.scoring import FORMULA as _SCORE_FORMULA

EN: dict[str, str] = {
    "檢測進行中,結束後才能打開樣本專案。": "A scan is running; open the sample project after it finishes.",
    "樣本專案解壓不了({}):請確認資料資料夾可以寫入,再試一次。":
        "The sample project could not be unpacked ({0}). Check that the data folder is writable, then try again.",
    "已複製": "Copied",
    "上次有 {} 次檢測沒有正常結束(程式被關掉或當掉),已記在歷史頁的「每一次執行」。":
        "{0} scan(s) did not finish last time (the app was closed or crashed). They are recorded under History, Every run.",
    "AI 審查會同時送出最多 {} 個檔案,下次檢測開始使用。": "AI review will send up to {0} files at once, starting with the next scan.",
    "AI 審查改回一個檔案一個檔案送,下次檢測開始使用。": "AI review will send one file at a time again, starting with the next scan.",
    "已儲存 {} 條自訂規則,下次檢測生效。": "Saved {0} custom rule(s). They apply from the next scan.",
    "已匯出 SBOM:{} 個套件。": "SBOM exported: {0} package(s).",
    "已匯出 SBOM,但專案裡沒有找到宣告套件的檔案。": "SBOM exported, but no file declaring packages was found in the project.",
    "測試的設定已儲存,下次檢測開始使用。": "Test settings saved. They apply from the next scan.",
    "已設定:程式開著、而且打開這個專案時,每天 {} 做一次快速檢測。":
        "Scheduled: while the app is open with this project, a quick scan runs every day at {0}.",
    "已關閉定時檢測。": "Scheduled scan turned off.",
    "下次檢測會比對行為基準。": "The next scan will compare against the behaviour baseline.",
    "下次檢測不會比對行為基準;已經建立的基準會留著。":
        "The next scan will not compare against the behaviour baseline. The existing baseline is kept.",
    "下次檢測會在副本上執行專案的測試。": "The next scan will run the project's tests on a copy.",
    "下次檢測不會執行專案的測試。": "The next scan will not run the project's tests.",
    "植入 {} 個 bug:抓到 {} 個,沒抓到 {} 個。": "Planted {0} bug(s): {1} caught, {2} missed.",
    "植入測試沒有跑完:{}": "The planted-bug test did not finish: {0}",
    "已儲存,下次檢測開始使用。": "Saved. Applies from the next scan.",
    "設定沒有變動。": "Nothing changed.",
    "已停用 {},下次檢測開始生效。": "Disabled {0}. Takes effect from the next scan.",
    "已改成只用這台電腦上的模型,程式碼不會送到雲端。": "Now using only models on this computer. Code will not be sent to the cloud.",
    "已允許使用雲端 AI。": "Cloud AI is now allowed.",
    "題庫 {} 題:召回率 {},精確率 {}。": "Benchmark of {0} case(s): recall {1}, precision {2}.",
    "題庫沒有跑完:{}": "The benchmark did not finish: {0}",
    "已匯出 {} 筆稽核紀錄到 {}": "Exported {0} audit record(s) to {1}",
    "沒有執行。只要不信任這個專案,就只用快速檢測(只讀檔案、不執行程式)。":
        "Not run. As long as this project is not trusted, only quick scans are used (files are read, no code runs).",
    "已移除專案 {} 和它的檢測紀錄。專案資料夾沒有被更動。":
        "Removed project {0} and its scan records. The project folder was not touched.",
    "專案設定已儲存。": "Project settings saved.",
    "已復原「{}」的標記。": "Undid the “{0}” mark.",
    "已標記為「{}」。標錯了可以按 Ctrl+Z 復原。": "Marked as “{0}”. Press Ctrl+Z to undo.",
    "已匯出修改工作單與回報範本:{}、{}。請 AI 代理改完後把結果填進回報範本,再從這裡匯入。這次是第 1 批({} 個問題);還有 {} 個問題,匯入回報後再匯出下一批。": "Exported the work sheet and report template: {0}, {1}. Have the AI agent fill in the template, then import it here. This is batch 1 ({2} findings); {3} more remain for the next batch after you import the report.",
    "已暫緩到 {}:在那之前不列在問題清單裡(狀態選「暫緩中」看得到)。": "Snoozed until {0}: hidden from the list until then (choose Snoozed in the status filter to see it).",
    "匯入失敗:{}": "Import failed: {0}",
    "已匯入 {} 個問題(來自 {}),都是僅供參考;在專案資料夾以外的 {} 個沒有匯入。": "Imported {0} findings from {1}, all for reference only; {2} outside the project folder were skipped.",
    "已匯入 {} 個問題(來自 {}),都是僅供參考。": "Imported {0} findings from {1}, all for reference only.",
    "已清掉匯入的問題。": "Imported findings cleared.",
    "已複製這一週的週報(Markdown),可以貼到週會或聊天室。": "Copied this week's report (Markdown); paste it into a meeting note or chat.",
    "修改包改成一次全部匯出(目前 {} 個)。數量很多時,AI 代理可能做不完或草草帶過,可以再改回分批。": "Fix packs now export everything at once ({0} now). With many findings an AI agent may not finish or may rush; you can switch back to batches.",
    "修改包改成每批最多 {} 個。": "Fix packs now hold up to {0} findings per batch.",
    "已匯出 {} 批修改包到 {}(共 {} 個問題,每批各有工作單與回報範本)。每一批的回報各自匯入。": "Exported {0} fix pack batches to {1} ({2} findings; each batch has its worksheet and report template). Import each batch's report separately.",
    # 第 37 代:只有 1 批時用單數;批次大小不一時,後面接著說明原因(PARTS 的「每批最多…」)
    "已匯出 1 批修改包到 {}(共 {} 個問題,每批各有工作單與回報範本)。每一批的回報各自匯入。": "Exported 1 fix pack batch to {0} ({1} findings, with its worksheet and report template). Import its report when the agent is done.",
    "已匯出 {} 批修改包到 {}(共 {} 個問題,每批各有工作單與回報範本)。每一批的回報各自匯入。{}": "Exported {0} fix pack batches to {1} ({2} findings; each batch has its worksheet and report template). Import each batch's report separately. {3}",
    "已匯出修改工作單與回報範本:{}、{}。請 AI 代理改完後把結果填進回報範本,再從這裡匯入。這次是第 1 批({} 個問題);還有 {} 個問題,匯入回報後再匯出下一批。{}": "Exported the work sheet and report template: {0}, {1}. Have the AI agent fill in the template, then import it here. This is batch 1 ({2} findings); {3} more remain for the next batch after you import the report. {4}",
    "目前沒有要匯出的問題(篩選之後沒有確認、還沒處理的問題)。": "Nothing to export: after the filter there are no confirmed, open findings.",
    "會分成 {} 批,一次寫太多檔案了(最多 {} 批)。請把每批的數量調大,或先篩選要交的範圍。": "That would be {0} batches, too many files at once (at most {1}). Raise the batch size or filter what to hand over first.",
    "已取消暫緩,回到問題清單。": "Snooze cancelled; the finding is back in the list.",
    "已存成筆記:附在 {} 上,問題詳情看得到。": "Saved as a note on {0}; it shows in the finding details.",
    "已存成筆記:這個回答沒有引用檔案,在問答頁的筆記裡看得到。": "Saved as a note. The answer cites no files; find it among the notes on the Q&A page.",
    "檔案改過了:自動做一次快速檢測(可以在專案設定關掉)。": "Files changed: running a quick scan automatically (turn it off in project settings).",
    "已標記為「{}」。{} 在這個專案已經被標誤報 {} 次(共 {} 個),問題詳情可以直接停用它。": "Marked as “{0}”. {1} has been marked a false positive {2} times in this project ({3} in all); you can turn it off from the finding details.",
    "已把 {} 個問題標記為「{}」(同一條規則 {})。標錯了可以按 Ctrl+Z 一次復原整批。": "Marked {0} findings as “{1}” (same rule {2}). Press Ctrl+Z to undo the whole batch.",
    "已取消標記。按 Ctrl+Z 可以復原。": "Mark removed. Press Ctrl+Z to undo.",
    "已匯出{}:{}": "Exported {0}: {1}",
    "已新增 {}(候選)。看過沒問題再按「納入檢測」。": "Added {0} as a candidate. Review it, then choose Adopt.",
    "已納入。下一次 AI 審查會用這個方法;因為檢測方法變了,所有檔案會重新審查一次。":
        "Adopted. The next AI review uses this method. Because the methods changed, every file is reviewed again.",
    "已停用,之後的 AI 審查不會用它。": "Disabled. Future AI reviews will not use it.",
    "已退回候選。": "Moved back to candidates.",
    "已刪除。": "Deleted.",
    "已列入待處理,下一次匯出修改包會包含它。": "Queued. The next fix package will include it.",
    "已存延伸指示,下一次匯出時會放進這個任務。": "Follow-up instructions saved. They go into this task in the next export.",
    "已套用:標記 {} 個,需要延伸 {} 個,等重新檢測 {} 個。": "Applied: {0} marked, {1} need follow-up, {2} waiting for a rescan.",
    "AI 複核沒有完成:{}": "AI re-check did not finish: {0}",
    "存不了 {}({}):檔案可能正在別的程式裡開著,或資料夾不能寫入。請關掉那個檔案,或換一個位置再匯出一次。":
        "Could not save {0} ({1}): the file may be open in another program, or the folder is read-only. "
        "Close the file, or export to another location.",
    "存不了第 {} 批({}):檔案可能正在別的程式裡開著,或資料夾不能寫入。前面 {} 批已經存好;請關掉那個檔案或換一個資料夾,再匯出一次。":
        "Could not save batch {0} ({1}): the file may be open in another program, or the folder is read-only. "
        "The first {2} batches were saved. Close the file or choose another folder, then export again.",
    "AI 複核完成時,回報已經換過或套用了,這次的複核結果沒有用上。":
        "The AI re-check finished after the report was replaced or applied, so its results were not used.",
    "模擬環境準備失敗:{}。請確認專案資料夾還在,再按「重新抽樣」。":
        "Could not prepare the sandbox: {0}. Check that the project folder still exists, then choose Resample.",
    "已存成測試檔:{}。用 pytest 執行它。": "Saved as a test file: {0}. Run it with pytest.",
    "已記下:這個回答有用。": "Noted: this answer was useful.",
    "已記下:這個回答有錯。之後可以在可信度頁看 AI 問答答對的比例。":
        "Noted: this answer was wrong. The Trust page shows how often AI answers are right.",
    "已取消這個回答的評價。": "Rating removed from this answer.",
    "報告已存到 {}": "Report saved to {0}",
    "清理完成:{} 次檢測改成只留摘要、刪掉 {} 個舊檔案,大約空出 {}。":
        "Clean-up done: {0} scans now keep only their summary, {1} old files deleted, about {2} freed.",
    "照現在的規則,沒有要清理的東西。": "Nothing to clean up under the current rules.",
    "那一版只留摘要(照保存規則清理過),沒有問題清單可以比較。請選其他版本。":
        "That version only keeps its summary (cleaned up by the retention rules), so it has no issue list to compare. Pick another version.",
    "那一版只留摘要(照保存規則清理過):分數、數量與時間還在,問題清單已經清掉了。":
        "That version only keeps its summary (cleaned up by the retention rules): the score, counts and time remain, but the issue list was removed.",
    '下次檢測會把常見的誤報類別改列為僅供參考。':
        'From the next scan, common false-positive categories are listed as reference only.',
    '下次檢測不會預篩常見的誤報類別,推測出來的問題全部照原樣計入。':
        'From the next scan, common false-positive categories are not pre-filtered; every inferred issue counts as is.',
    '下次檢測會預篩這一類。':
        'From the next scan, this category is pre-filtered.',
    '下次檢測不再預篩這一類,這類問題照原樣計入。':
        'From the next scan, this category is no longer pre-filtered and counts as is.',
    "已複製 GitHub Actions 設定。裡面安裝 Argus 那一行,請改成你們放 Argus 的位置。":
        "GitHub Actions setup copied. Change the line that installs Argus to where your team keeps Argus.",
    "已複製 GitLab CI 設定。裡面安裝 Argus 那一行,請改成你們放 Argus 的位置。":
        "GitLab CI setup copied. Change the line that installs Argus to where your team keeps Argus.",
    "已複製命令列。命令列沒有按模組的範圍,複製的是檢查整個專案的命令。":
        "Copied the command line. The command line has no per-module scope, so this command checks the whole project.",
    "已複製命令列。放在 CI 時可以加上 --gate:品質門檻沒過就以結束碼 2 擋下。":
        "Copied the command line. In CI, add --gate to fail with exit code 2 when the quality gate fails.",
    "已複製 Markdown 摘要,可以貼到 PR、聊天室或 CI 的工作摘要。":
        "Copied the Markdown summary. Paste it into a PR, a chat or a CI job summary.",
    "已匯出 {} 筆到 {}": "Exported {0} row(s) to {1}",
    "已匯出到 {}": "Exported to {0}",
    "已複製這次檢測的細節。": "Copied the details of this scan.",
    "設定已儲存,下次檢測開始使用。": "Settings saved. They apply from the next scan.",
    "金鑰已加密存在這台電腦,下次檢測開始使用。": "Key saved encrypted on this computer. Used from the next scan.",
    "已移除儲存的金鑰。": "Saved key removed.",
    "已把「{}檢測」設成這個專案的預設方式。": "Set “{0}” as this project's default scan mode.",
    "已復原範圍選取:{} 個模組、{} 個檔案。": "Scope selection restored: {0} module(s), {1} file(s).",
    "已取消檢測,沒有儲存這次的結果。": "Scan cancelled. Its results were not saved.",
    "你離開時檢測做完了:新出現 {} 個、修好 {} 個,評級 {}。":
        "The scan finished while you were away: {0} new, {1} fixed, grade {2}.",
    "不能存在被檢測的專案資料夾裡,請選別的位置。": "You can't save inside the scanned project folder. Choose another location.",
    "找不到這個 Python:{}。請確認路徑,或留空改用 Argus 自己的 Python。":
        "Python not found: {0}. Check the path, or leave it empty to use Argus's own Python.",
    "定時檢測今天跳過:專案設定會執行專案自己的測試,但還沒信任這個專案。手動檢測一次並選擇信任,之後就會照常執行。":
        "Today's scheduled scan was skipped: the project settings run the project's own tests, but the project is not "
        "trusted yet. Run one scan by hand and choose Trust, then scheduled scans run as usual.",
    "停用規則要寫理由,之後別人才知道為什麼關掉。": "Give a reason for disabling a rule, so others know why it was turned off.",
    "已重新啟用 {},下次檢測開始生效。": "Re-enabled {0}. Takes effect from the next scan.",
    "找不到資料夾:{}。請確認資料夾還在,再重新選一次。": "Folder not found: {0}. Check that it still exists, then choose it again.",
    "沒有可以復原的標記。": "No mark to undo.",
    "找不到 {}:可能被移走、改名或刪除了。重新檢測一次,清單就會更新。":
        "Can't find {0}: it may have been moved, renamed or deleted. Scan again to update the list.",
    "沒辦法打開 {}:這台電腦沒有設定開啟這種檔案的程式。可以在檔案總管對它按右鍵選「開啟方式」。":
        "Can't open {0}: no program is set to open this kind of file. In File Explorer, right-click it and choose Open with.",
    "已複製 {}": "Copied {0}",
    "上一個工作還在進行,請等它做完。": "The previous task is still running. Wait for it to finish.",
    "{}失敗:{}": "{0} failed: {1}",
    "已複製建議的修補(diff)。可以用 git apply 套用,或對照著手動修改。":
        "Copied the suggested fix (diff). Apply it with git apply, or make the change by hand.",
    "已複製修改指令,可以直接貼給 AI 代理。": "Copied the fix instructions. Paste them straight to an AI agent.",
    "重新檢測對帳:{} 個問題確認修好,{} 個還在(留在需要延伸,下一步是匯出延伸修改包)。":
        "Rescan check: {0} finding(s) confirmed fixed, {1} still there (kept as needing follow-up; next, export a "
        "follow-up package).",
    "已匯出專案管制表:{}": "Exported the project control table: {0}",
    "已匯出修改結果報告:{}": "Exported the fix results report: {0}",
    "目前沒有需要延伸的問題。": "No findings need follow-up right now.",    "沒有可以抽的函式。目前只支援 Python 檔案最上層的函式。": "No functions to sample. Only top-level functions in Python files are supported.",
    "沒有「有問題又可以直接測」的函式。": "No function both has a finding and can be tested directly.",
    "這個問題不在可以直接測的函式裡(目前只支援 Python 檔案最上層的函式)。":
        "This finding is not in a function that can be tested directly (only top-level functions in Python files).",
    "還沒有執行過的測試可以存。先在這一頁執行幾組模擬資料。": "No test runs to save yet. Run a few sample inputs on this page first.",
    "這個工具不寫入被檢測的專案。請先存在別的位置,再自己複製到專案的 tests 資料夾。":
        "Argus does not write into the scanned project. Save it elsewhere first, then copy it into the project's tests folder.",
    "已匯出測試紀錄:{}": "Exported the test log: {0}",
    "這看起來不是 Claude 的 API 金鑰。金鑰以 sk-ant- 開頭,中間沒有空白。":
        "This does not look like a Claude API key. Keys start with sk-ant- and contain no spaces.",
    "已複製這次出錯的細節,可以貼給幫你查問題的人。": "Copied the error details. Paste them to whoever is helping you.",
    "沒有可以復原的範圍選取。": "No scope selection to undo.",
    "匯出失敗:{}": "Export failed: {0}",
    "已匯出診斷包:{}(不含程式碼與金鑰)。": "Exported the diagnostics package: {0} (no code or keys included).",
    "已備份到 {}。AI 金鑰沒有放進備份,換電腦時要重新貼一次。":
        "Backed up to {0}. AI keys are not in the backup; paste them again on a new computer.",
    "備份檔沒問題{}。請關掉 Argus 再打開,就會換成備份的資料;現在的資料會另存一份。":
        "The backup file is fine{0}. Close and reopen Argus to switch to the backed-up data; the current data is kept "
        "as a separate copy.",
    "不能用這個檔案還原:{}。請選 Argus「備份檢測紀錄」存下來的 .zip。":
        "Can't restore from this file: {0}. Choose a .zip saved by Argus's Back up scan records.",
    "檢測進行中,結束後才能切換到其他專案。": "A scan is running. You can switch projects when it finishes.",
    "存不進去 {}({}):請確認這個檔案沒有被其他程式開著或設成唯讀({}),再試一次。":
        "Can't save {0} ({1}): make sure no other program has it open and it isn't read-only ({2}), then try again.",
    "已匯出第 {} 輪的延伸修改包({} 個問題):{}、{}。": "Exported the round {0} follow-up package ({1} finding(s)): {2}, {3}.",
    "已匯出修改工作單與回報範本:{}、{}。請 AI 代理改完後把結果填進回報範本,再從這裡匯入。":
        "Exported the work order and report template: {0}, {1}. Have the AI agent fill in the template when done, "
        "then import it here.",
    "金鑰沒有存成功:{}": "The key was not saved: {0}",
    "{}時出錯:{}: {}。再試一次;還是不行的話,到設定的異常紀錄看細節。":
        "Error while {0}: {1}: {2}. Try again; if it keeps failing, see Settings, Incidents for details.",
    "存不了 {}({}):檔案可能正在 Excel 裡開著。請關掉那個檔案,或換一個檔名再匯出一次。":
        "Can't save {0} ({1}): the file may be open in Excel. Close it, or export again under another name.",
    "已經用郵件程式開好一封回饋信;寫好之後由你按寄出。": "Your mail app has a feedback email ready; send it when you are done writing.",
    "已複製回饋信的收件人與範本({}),可以貼到網頁信箱。": "Copied the feedback address ({0}) and template; paste them into your webmail.",
    "網址要以 http:// 或 https:// 開頭。": "The URL must start with http:// or https://.",
    "已改用 {},下次檢測開始使用。": "Switched to {0}; used from the next scan.",
    "這看起來不是 API 金鑰:太短或中間有空白。": "This does not look like an API key: it is too short or contains spaces.",
    "{} 的金鑰通常以 {} 開頭,請確認沒有貼錯。": "{0} keys usually start with {1}; please check that you pasted the right one.",
    "名稱、網址(http:// 或 https:// 開頭)、模型都要填。": "Fill in the name, the URL (starting with http:// or https://) and the model.",
    "已新增 {};選它、貼上金鑰之後就可以使用。": "Added {0}; select it and paste its key to start using it.",
    "{} 的金鑰已安全地存在這台電腦。": "The {0} key is stored securely on this computer.",
}

# 句子裡的值本身也是組出來的中文(工作的名稱、開啟的動作、備份時間):同樣的方式換成英文
PARTS: dict[str, str] = {
    # 第 37 代:批次大小不一時的說明(Backend._batch_note)
    "每批最多 {} 個,這次分成 {} 個:同一個檔案的問題放在同一批,最嚴重的問題嚴重度不同的檔案也不放在同一批。":
        "Batches hold up to {0} findings; these batches hold {1}, because findings in the same file stay in one batch "
        "and files whose most severe finding differs in severity are not put in the same batch.",
    "每批最多 {} 個,這次分成 {} 個:同一批只放同一個負責人的問題,同一個檔案的問題也放在同一批。":
        "Batches hold up to {0} findings; these batches hold {1}, because each batch holds one owner's findings "
        "and findings in the same file stay in one batch.",
    "匯出 {}({} 筆)": "Exporting {0} ({1} rows)",
    "匯出{}({} 個問題)": "Exporting {0} ({1} findings)",
    "備份檢測紀錄": "Backing up scan records",
    "匯出診斷包": "Exporting the diagnostics package",
    "匯入修改回報": "Importing the fix report",
    # 第 38 代:HTML、CSV、修改包在背景匯出時進度卡的標題
    "匯出修改包": "Exporting the fix pack",
    "匯出延伸修改包({} 個問題)": "Exporting the follow-up fix pack ({0} findings)",
    "匯出全部的修改包({} 個問題)": "Exporting all fix pack batches ({0} findings)",
    "開啟專案": "opening the project",
    "載入這一次的檢測": "loading this scan",
    "(備份時間 {})": " (backed up {0})",
    # 規則引擎的工具名稱與它檢查什麼(scan.py 的 TOOL_LABELS 與 purposes)
    "複雜度分析": "Complexity analysis", "密碼外洩掃描": "Secret scanning", "資料流污點分析": "Taint analysis",
    "資料庫結構檢查": "Database schema check", "pip-audit(套件漏洞)": "pip-audit (package vulnerabilities)",
    "git 變更紀錄": "git history", "專案自己的測試": "The project's own tests", "行為基準比對": "Behaviour baseline",
    "邏輯檢查": "Logic checks", "結構檢查": "Structure checks", "套件宣告比對": "Package declarations",
    "函式與檔案長度": "Function and file length", "套件版本檢查": "Package version check",
    "JS/TS 基本檢查": "JS/TS basic checks", "危險寫法規則": "Dangerous pattern rules", "設定檔檢查": "Config file checks",
    "程式碼衛生": "Code hygiene",
    "常見錯誤與陷阱": "common mistakes and pitfalls", "Python 資安問題": "Python security problems",
    "函式複雜度": "function complexity", "寫死的密碼與金鑰": "hard-coded passwords and keys",
    "過長的函式與過大的檔案": "overlong functions and oversized files", "沒有鎖定版本的套件": "unpinned packages",
    "JavaScript 與 TypeScript 的危險寫法": "dangerous JavaScript and TypeScript code",
    "跨語言的資安與錯誤模式": "security and bug patterns across languages", "金鑰外洩": "leaked keys",
    "Python 套件的已知漏洞": "known vulnerabilities in Python packages",
    "JavaScript 與 TypeScript 的錯誤": "JavaScript and TypeScript errors", "npm 套件的已知漏洞": "known vulnerabilities in npm packages",
    "各語言的危險寫法": "dangerous code in each language", "容器與部署設定檔": "container and deployment config",
    "衝突標記、重複程式碼、TODO、測試、SQL 檔": "conflict markers, duplicate code, TODOs, tests and SQL files",
    "各語言相依套件的已知漏洞": "known vulnerabilities in dependencies", "C 與 C++ 的錯誤": "C and C++ errors",
    "Go 的資安問題": "Go security problems", "Rails 的資安問題": "Rails security problems",
    "Python 的型別錯誤": "Python type errors",
}

# 問答頁的建議問題與「AI 還不能用」的說明(不是畫面下方的通知,所以另外一張表;sentences 的 ASK)
# 可信度分級的依據(trust/tiers.py 的句子;第 32 代):問題細節的「為什麼這樣判定」
BASIS = {
    "在測試頁用模擬資料實際重現過:注入的資料原封不動進到了危險操作。":
        "Reproduced on the Tests page with mock data: the injected data reached the dangerous operation unchanged.",
    "AI 對這個問題的信心不足,或反方審查認為它可能不是問題。":
        "The AI is not confident about this issue, or the adversarial review thinks it may not be a problem.",
    "這個結果還沒有被確認。": "This result has not been confirmed yet.",
    "有 {} 個互相獨立的來源指到同一處:{}。": "{0} independent sources point to the same place: {1}.",
    "這是直接觀察到的事實(例如循環依賴、語法錯誤、寫在檔案裡的金鑰、漏洞資料庫的紀錄),不是推測。":
        "This is a directly observed fact (for example a circular dependency, a syntax error, a key written in a file, "
        "or a vulnerability database record), not a guess.",
    "只有 AI 找到。AI 引用的程式碼已經核對確實存在,它自己的信心是 {}。":
        "Found only by the AI. The code it quotes was checked and does exist; its own confidence is {0}.",
    "只有 AI 找到,而且它自己的信心只有 {}。": "Found only by the AI, and its own confidence is only {0}.",
    "AI 可能誤解程式的用意;沒有其他工具佐證。": "The AI may have misread what the code intends; no other tool backs it up.",
    "這是從程式的結構推測的:沒有執行,也不知道程式之外的情況(例如身分檢查做在閘道、函式被別的專案呼叫)。"
    "它指出的是「值得確認的地方」,不是確定的問題。":
        "This is inferred from the structure of the code: nothing was run, and what happens outside the code is unknown "
        "(for example authentication done at a gateway, or the function being called by another project). "
        "It points to something worth checking, not a certain problem.",
    "這是逐行比對寫法的規則:只看這一行長什麼樣子,不知道變數的值從哪裡來。寫法存在,但不一定有風險。":
        "This is a line-by-line pattern rule: it only sees what this line looks like, not where the values come from. "
        "The pattern is there, but it is not necessarily a risk.",
    "這是逐行追到的資料流:追得到外部輸入經過變數、傳給函式(部分語言包含其他檔案的函式)之後流到這裡,"
    "但不認得自己寫的檢查函式。中間如果有檢查,這個問題可能不成立。":
        "This is a line-by-line data flow: external input was followed through variables and function calls "
        "(in some languages across files) to this point, but home-made validation functions are not recognised. "
        "If there is a check in between, this issue may not hold.",
    "由 {} 判定。它分析的是語法結構或資料的流向,不是單純比對文字;沒有第二個來源佐證。":
        "Decided by {0}. It analyses syntax structure or data flow rather than matching text; no second source backs it up.",
    "由 {} 判定,這個來源的準確度還沒有評估過。": "Decided by {0}; the accuracy of this source has not been evaluated yet.",
    "已經有人標記過這個問題。": "Someone has already marked this issue.",
}

ASK = {
    '機密存在本機磁碟': 'Secrets stored on local disk',
    '機密怎麼存在磁碟上通常由部署或其他程序管理,不是這段程式碼的漏洞': 'How secrets are stored on disk is usually handled by deployment or other processes, not a flaw in this code',
    '一般欄位缺少輸入驗證': 'Missing input validation on ordinary fields',
    '一般欄位缺少輸入驗證,沒有證明會造成具體問題前不算數': 'Missing validation on non-security fields does not count until a concrete problem is shown',
    '引用的程式碼和那幾行對不上(列為僅供參考)': 'Quoted code does not match those lines (reference only)',
    '信心不足(列為僅供參考)': 'Low confidence (reference only)',
    '資安問題沒有寫出攻擊情境(列為僅供參考)': 'Security finding without an attack scenario (reference only)',
    '行號不在檔案裡(丟掉)': 'Line numbers outside the file (dropped)',
    '格式不對(丟掉)': 'Malformed (dropped)',
    '這次改了 {} 行(超過 400 行),一次審不完,建議分批看或拆成幾次提交。': '{0} lines changed (over 400): too much to review at once; review in parts or split the commit.',
    '上一版沒有留下內容,比不出改了什麼': 'No earlier copy was kept, so the change cannot be compared',
    '一模一樣的寫法': 'Exactly the same code',
    '呼叫同一個 {}': 'Calls the same {0}',
    '呼叫同名的 .{}': 'Calls a method named .{0}',
    '拿掉了 {} 個檢查': 'Removed {0} check(s)',
    '改到{}': 'Touches {0}',
    '改到 {} 行判斷或計算': 'Changes {0} line(s) of conditions or calculations',
    '新增的檔案': 'New file',
    '沒有對應的測試': 'No matching test',
    '只改了註解或空白': 'Only comments or whitespace changed',
    '測試檔': 'Test file',
    '文件、畫面或設定': 'Docs, UI or configuration',
    '沒有改到判斷或計算': 'No conditions or calculations changed',
    '改了 {} 個程式檔:每一個都值得看過。': '{0} code files changed: worth looking at each one.',
    '改了 {} 個程式檔:先看高風險的 {} 個。': '{0} code files changed: look at the {1} high-risk ones first.',
    '改了 {} 個程式檔,沒辦法每一個都深看:只看高風險的 {} 個。': '{0} code files changed, too many to review in depth: look only at the {1} high-risk ones.',
    '這次的檢測方式不用 AI': 'This scan mode uses no AI',
    '專案設定指定不送給 AI': 'Project settings say not to send it to AI',
    '到了這次的 AI 費用上限,後面的沒有送': 'The AI cost cap for this scan was reached, so later files were not sent',
    'AI 審查這個檔案時失敗': 'AI review of this file failed',
    '這次沒有輪到(例如只檢查一部分範圍)': 'Not reached this time (for example, only part of the project was scanned)',
    '阻斷服務、資源耗盡': 'Denial of service, resource exhaustion',
    '這類問題在程式碼層面很難判斷是否真的會發生,多半要看部署與流量;常常是誤報':
        'Whether this really happens usually depends on deployment and traffic, not this code; often a false positive',
    '缺少速率限制': 'Missing rate limiting',
    '速率限制通常在閘道或伺服器設定,不在這段程式碼':
        'Rate limits usually live in the gateway or server settings, not in this code',
    '資源沒有關閉': 'Resources not closed',
    '檔案或連線沒有關閉屬於資源管理,不是資安漏洞;Python 的 with 與垃圾回收多半會處理':
        "Unclosed files or connections are resource management, not a security hole; Python's with and garbage collection usually handle them",
    '開放重新導向': 'Open redirect',
    '開放重新導向的影響通常很小,而且常常是刻意的設計':
        'Open redirects usually have little impact and are often intended',
    '正規表示式注入、ReDoS': 'Regex injection, ReDoS',
    '正規表示式注入與 ReDoS 很少能真的被利用':
        'Regex injection and ReDoS are rarely exploitable in practice',
    '記憶體安全(不是 C/C++)': 'Memory safety (not C/C++)',
    '有記憶體管理的語言不會有這類問題;只有 C/C++ 才算數':
        'Memory-managed languages cannot have these problems; they only count for C/C++',
    '文件裡的內容': 'Content in documentation',
    '文件(Markdown、純文字)不會被執行;裡面的範例程式碼不是漏洞':
        'Documentation (Markdown, plain text) is never run; example code in it is not a vulnerability',
    'HTML 裡的 SSRF': 'SSRF in HTML',
    'HTML 檔在瀏覽器裡執行,沒有伺服器端請求偽造的問題':
        'HTML files run in the browser, so server-side request forgery does not apply',
    "上次檢查時連不上 Ollama:請先啟動 Ollama,或到「設定 → AI 審查」重新檢查。":
        "Ollama could not be reached at the last check: start Ollama, or check again in Settings → AI review.",
    "還沒有設定 Claude 的金鑰:請到「設定 → AI 審查」貼上金鑰並按「儲存金鑰」,或改用這台電腦上的 Ollama。":
        "No Claude key yet: paste one in Settings → AI review and press Save key, or use Ollama on this computer instead.",
    '{} 有 {} 個嚴重或高風險的問題,應該先修哪一個?為什麼?':
        '{0} has {1} critical or high issues. Which should be fixed first, and why?',
    '這個檔案的嚴重與高風險問題最多({} 個):{}':
        'This file has the most critical and high issues ({0}): {1}',
    '「{}」這類問題出現了 {} 次,有沒有一次解決的做法?':
        '“{0}” appears {1} times. Is there one way to fix them all?',
    '規則 {} 是這次最常出現的問題({} 個)':
        'Rule {0} is the most frequent issue this time ({1})',
    '這一版新出現的 {} 個問題,集中在哪些改動?{} 改了什麼?':
        'Which changes caused the {0} new issues in this version? What changed in {1}?',
    '和上一版比新出現 {} 個,最多在 {}':
        '{0} new since the previous version, most of them in {1}',
    '外部輸入沒有驗證就流到危險操作的 {} 個地方,哪一個最容易被利用?':
        'Of the {0} places where unvalidated external input reaches a dangerous operation, which is easiest to exploit?',
    '資料流分析找到 {} 條外部輸入到危險操作的路徑':
        'Data-flow analysis found {0} paths from external input to a dangerous operation',
    '{} 是整個專案風險最高的檔案,改它之前要注意什麼?':
        '{0} is the riskiest file in the project. What should I watch out for before changing it?',
    '風險地圖第一名:{}':
        'Top of the risk map: {0}',
    '最應該先修的三個問題是什麼?為什麼?':
        'Which three issues should be fixed first, and why?',
    '哪些函式會寫入資料庫?':
        'Which functions write to the database?',
    '哪個模組被最多人依賴,改它要注意什麼?':
        'Which module do the most others depend on, and what should I watch out for when changing it?',
    '有沒有外部輸入沒有驗證就使用的地方?':
        'Is external input used anywhere without validation?',
    '通用':
        'General',
}

# 檢測過程頁(檢測的目的、步驟的進度)、評級的上限、費用頁的說明:不是畫面下方的通知,另外一張表
# (sentences 的 SCAN;Backend._ui_text 用它)
SCAN: dict[str, str] = {
    # 可信度頁「健康分數是怎麼算出來的」:算法的說明(整段固定,和 HTML 報告的英文同一份;R4-1)
    _SCORE_FORMULA: _SCORE_FORMULA_EN,
    # 檢測台:建議的範圍與這次的範圍(R7-1)
    "還沒有檢測過:第一次請檢查整個專案,之後才能只檢查異動或指定範圍。":
        "First scan: check the whole project. After that you can check only the changes or a chosen scope.",
    "檢查規則或知識庫和上一次不同:只檢查一部分的話,沒改過的檔案就不會用新的規則檢查,建議全專案。":
        "The rules or knowledge base changed since the last scan. A partial scan would not check unchanged files "
        "with the new rules, so check the whole project.",
    "正在比對哪些檔案改過,比完就會給建議。": "Comparing which files changed; a suggestion follows when that is done.",
    "和上一次比沒有異動。想換一種方式(例如加上 AI)再看一次,就選全專案。":
        "Nothing changed since the last scan. To look again another way (for example with AI), choose Whole project.",
    "只改了 {} 個檔案(約 {}),建議只檢查異動,其他沿用上一次的結果,最快。":
        "Only {0} file(s) changed (about {1}). Checking only the changes and reusing the last results is fastest.",
    "改了 {} 個檔案(約 {}),改得多時全專案檢查比較單純,也不會漏掉跨檔案的影響。":
        "{0} files changed (about {1}). With this many changes a whole-project scan is simpler and does not miss "
        "cross-file effects.",
    "這個專案還沒有檢測過。先做一次全專案檢測,建立所有模組的關聯之後,就可以按模組檢測。":
        "This project has not been scanned yet. Scan the whole project once to map how the modules relate; "
        "then you can scan by module.",
    "還沒開啟專案。": "No project is open.",
    "正在整理各個模組的檔案與問題…": "Gathering each module's files and issues…",
    "還沒有選:在圖上點模組或檔案(點到的就檢查),或用搜尋找檔案。":
        "Nothing picked yet: click modules or files on the map (what you click is checked), or search for a file.",
    "這次檢測整個專案。": "This scan checks the whole project.",
    "已經沒問題、也沒有改過的檔案會略過。": "Files with no issues and no changes are skipped.",
    "正在比對哪些檔案和上一次不一樣…": "Comparing which files differ from the last scan…",
    "和上一次檢測比,沒有改過或新加的程式檔。": "No code files were changed or added since the last scan.",
    "和上一次檢測比:改過 {} 個、新增 {} 個、刪除 {} 個,這次檢查 {} 個檔案(全專案 {} 個),其他沿用上一次的結果。":
        "Since the last scan: {0} changed, {1} added, {2} deleted. This scan checks {3} file(s) ({4} in the whole "
        "project) and reuses the last results for the rest.",
    "和上一次檢測比:改過 {} 個、新增 {} 個、刪除 {} 個,加上匯入了它們的 {} 個,這次檢查 {} 個檔案(全專案 {} 個),其他沿用上一次的結果。":
        "Since the last scan: {0} changed, {1} added, {2} deleted, plus {3} that import them. This scan checks {4} "
        "file(s) ({5} in the whole project) and reuses the last results for the rest.",
    "和 {} 比,這個分支沒有改過或新加的程式檔。": "Compared with {0}, this branch has no changed or added code files.",
    "這個分支相對 {}(分岔點 {})改了 {} 個程式檔,含還沒提交的修改;只檢查這些(全專案 {} 個),其他沿用上一次的結果。":
        "This branch changed {2} code file(s) against {0} (fork point {1}), including uncommitted changes. Only these "
        "are checked ({3} in the whole project); the rest reuse the last results.",
    "執行 {},檢查:{}": "Running {0}: {1}",
    "全專案": "Whole project",
    "按模組": "By module",
    "確認修改": "Verify fixes",
    "整個專案重新檢查一次": "Check the whole project again",
    "整個專案重新檢查;AI 只重新審查改過的檔案,用來確認代理的修改":
        "Check the whole project again; AI reviews only the changed files, to confirm the agent's fixes",
    "還有 {} 個嚴重問題沒解決,評級最高 D": "{0} critical issue(s) still open, so the grade is at most D",
    "還有 {} 個嚴重問題沒解決,評級最高 C": "{0} critical issue(s) still open, so the grade is at most C",
    "還有 {} 個高風險問題沒解決,評級最高 B": "{0} high-risk issue(s) still open, so the grade is at most B",
    "第一次檢測,全部都要送 AI 審查": "First scan: everything goes to AI review",
    "上一次用的是別的檢測方式,AI 要全部重新審查": "The last scan used another mode, so AI reviews everything again",
    "上一次沒有跑 AI,這次全部都要審查": "The last scan did not run AI, so everything is reviewed",
    "換了 AI 模型,全部都要重新審查": "The AI model changed, so everything is reviewed again",
    "所有檔案都改過,全部都要送 AI 審查": "Every file changed, so everything goes to AI review",
    "{} 行沒改過,沿用上次的 AI 結果": "{0} unchanged lines reuse the last AI results",
    # 檢查新版本(設定 → 關於與維護)
    "有新版本:{}(目前是 {})。": "A new version is available: {0} (you have {1}).",
    "已經是最新的正式版({})。": "You have the latest release ({0}).",
    "讀不到版本資訊({})。請確認這台電腦連得上網路,稍後再試。":
        "Could not read the version information ({0}). Check the internet connection and try again later.",
    "現在是離線模式,不檢查新版本。": "Offline mode is on, so updates are not checked.",
    "版本資訊的格式不對。": "The version information is not in the expected format.",
    "正在檢查…": "Checking…",
    # 檢測台的「開始前的檢查」(Backend.launchChecks)
    "這個方式不用 AI,沒有費用。": "This mode does not use AI, so there is no cost.",
    # 總覽「改了什麼」:改過的程式檔有幾個沒有經過 AI(backend._unseen_note;R10-1)
    "這次是{}檢測,沒有 AI 審查:改過的 {} 個程式檔沒有經過 AI。":
        "This was a {0} scan with no AI review: {1} changed code files did not go through AI.",
    "改過的檔案裡有 {} 個這次沒有送給 AI(到達費用上限、被設定排除,或 AI 沒有設定好),只經過規則檢查。":
        "{0} changed files were not sent to AI this time (cost limit reached, excluded in the settings, or AI not set up) "
        "and were checked by the rules only.",
    # 同一張卡片接在後面的兩句(R1-1):上次有、這次沒跑的檢查;不在檢測範圍、和上次不一樣的檔案
    "上次有、這次沒有執行的檢查:{}。": "Checks that ran last time but not this time: {0}.",
    "另外有 {} 個不在檢測範圍的檔案和上次不一樣(被設定排除、太大,或是產生的檔案):{}。裡面改了什麼沒有檢查。":
        "Also, {0} files outside the scan (excluded in the settings, too large, or generated) changed since last time: "
        "{1}. What changed in them was not checked.",
    "有 {} 項檢查這次不會執行(工具沒安裝或沒有設定):{}。「檢查項目」頁有原因與安裝方式。":
        "{0} checks will not run this time (tool not installed or not set up): {1}. The Checks page explains why and how to install them.",
    "這個方式需要的檢查工具都裝好了。": "All the check tools this mode needs are installed.",
    "可用記憶體只剩 {} GB:大型專案可能會比較慢,會自動減少同時處理的數量。":
        "Only {0} GB of memory is free. Large projects may be slower; fewer files will be processed at once.",
    "可用記憶體 {} GB。": "{0} GB of memory free.",
    "排除的資料夾 {} 個:{}": "{0} excluded folder(s): {1}",
    "預設不檢測的資料夾 {} 個:{}(複本、草稿、第三方套件;要檢測請寫在 .argus.toml 的 include)":
        "{0} folder(s) skipped by default: {1} (copies, scratch files, third-party packages; list them under include in .argus.toml to scan them)",
    "會在專案的複本上執行函式(行為基準);原本的專案不會被修改。":
        "Functions will run on a copy of the project (behaviour baseline); the original project is not changed.",
    "沒有設定 AI:這個方式裡 AI 的部分會跳過。可以到「設定 → AI 審查」設定。":
        "No AI is set up, so the AI parts of this mode will be skipped. You can set one up in Settings → AI review.",
    "Claude 的金鑰還沒設定,AI 的部分沒辦法執行。請到「設定 → AI 審查」貼上金鑰。":
        "The Claude key is not set, so the AI parts cannot run. Paste a key in Settings → AI review.",
    "還沒有設定 {} 的金鑰:請到「設定 → AI 審查」貼上金鑰並按「儲存金鑰」。":
        "No {0} key yet: paste one in Settings → AI review and press Save key.",
    "AI:{}({})": "AI: {0} ({1})",
    "AI:{}": "AI: {0}",
}

# 架構的型態(graph/units.py):判斷的依據與「圖上沒有涵蓋什麼」。架構圖右邊的說明與可信度頁都會顯示
# (sentences 的 UNITS;Backend.units 用它)
UNITS: dict[str, str] = {
    "架構圖與網狀圖只畫每個單位內部的匯入關係。單位之間用 HTTP 呼叫的地方不會畫成連線。":
        "The architecture map and the network only draw imports inside each unit. HTTP calls between units are not "
        "drawn as links.",
    "透過訊息佇列傳遞的資料不會出現在資料流分析裡:發送端與接收端被當成沒有關係。":
        "Data passed through a message queue does not show up in the data-flow analysis: the sender and the receiver "
        "are treated as unrelated.",
    "循環依賴的檢查只看得到程式之間的匯入,看不到服務之間互相呼叫形成的循環。":
        "The circular-dependency check only sees imports between files, not loops formed by services calling each "
        "other.",
    "找到 {} 個有建置或部署設定的資料夾:{}": "Found {0} folder(s) with build or deployment settings: {1}",
    "沒有找到 pyproject、package.json、Dockerfile 這類設定檔。":
        "No settings file such as pyproject, package.json or Dockerfile was found.",
    "前端框架:{}": "Front-end framework: {0}",
    "docker-compose 定義了 {} 個服務。": "docker-compose defines {0} service(s).",
    "{} 個檔案用到訊息佇列:{}": "{0} file(s) use a message queue: {1}",
}

# 可信度頁「這次改的行」、總覽「改了什麼」:改過的行有幾行被實際執行過(backend._lines_note 的英文;R4-1)
LINES_NOTE: dict[str, str] = {
    "checks": "the rules",
    "checks_ai": "the rules and AI",
    "static": "{0} lines of Python changed this time. No behaviour check ran, so these lines were only checked by {1}; "
              "logic errors (an inverted condition, an item left out) are not caught this way.",
    "head": "{0} lines of Python changed this time. The behaviour check actually ran {1} of them with mock data",
    "blind": "; the other {0} lines never ran and were only checked by {1}: {2}.",
    "where": "{0} lines {1}",
}
# 可信度頁:檢測前自我檢查的樣本名稱(trust/selfcheck.SAMPLES)與「最可能還藏著問題的地方」的理由(trust/reach.risk)
# (sentences 的 TRUST;Backend._trust_rows 用它;R4-1)
TRUST: dict[str, str] = {
    "資料流:外部輸入組進 SQL": "Data flow: external input built into SQL",
    "資料流:參數化查詢不能報": "Data flow: a parameterised query must not be reported",
    "金鑰外洩:寫在檔案裡的金鑰": "Leaked keys: a key written in a file",
    "金鑰外洩:從環境變數讀取不能報": "Leaked keys: reading from an environment variable must not be reported",
    "寫法規則:PHP 的 eval": "Pattern rules: PHP eval",
    "JavaScript 規則:eval": "JavaScript rules: eval",
    "設定檔:容器用 root 執行": "Config files: container runs as root",
    "分支多(複雜度 {})": "many branches (complexity {0})",
    "{} 個檔案依賴它": "{0} files depend on it",
    "這次改過": "changed this time",
    "沒有實際執行過(這次的檢測方式不含實測)": "never actually run (this scan mode has no runtime check)",
    "{} 個函式裡有 {} 個沒有被執行到": "{1} of {0} functions never ran",
    "不是 Python,只有規則看過,沒有實測": "not Python: checked by rules only, no runtime check",
    "已經有 {} 個問題": "{0} issues already",
}