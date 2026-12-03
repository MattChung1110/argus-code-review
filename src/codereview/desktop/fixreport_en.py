"""匯入修改回報(FixReportDialog)與幾個對話框的句子的英文(sentences 的 FIXREPORT、FIXREPORT_PARTS、DIALOG)。

鍵是程式裡的原句樣板(f 字串的值寫成 {},一個字都不能差),值是英文,{0}、{1}… 指第幾個值。
FIXREPORT:fixreport.verify()、parse_report()、decode_report()、review_claims() 與 Backend.load_fix_report()
給畫面的整句(每個任務的判定、對話框上方的提醒)。tests/test_fixreport_english.py 會從程式收集每一個樣板,
確認都有英文。存起來的(歷史、稽核紀錄)仍是中文原句:只有畫面在英文介面時換。
FIXREPORT_PARTS:整句裡的值本身也是中文時(開頭那一句、缺的證據、結論的名稱)。
DIALOG:信任專案的原因(Backend.TRUST_REASONS)與 AI 測試連線的結果(maintenance.test_ai、test_other)。
"""
from __future__ import annotations

FIXREPORT: dict[str, str] = {
    # parse_report:每個任務的格式問題、整份回報的問題
    "沒有指紋,不知道是哪個問題": "No fingerprint, so it is not clear which finding this is.",
    "看不懂結論「{}」": "Could not understand the result “{0}”.",
    "沒有寫結論": "No result was given.",
    "有一個程式碼區塊沒有關閉(少了結尾的 ```),後面的內容可能讀錯。":
        "A code block is not closed (the closing ``` is missing), so what follows may be read wrongly.",
    "檔案裡找不到任何任務。請確認是用「回報範本」填的,每個任務以「## T001」這樣的標題開始。":
        "No tasks found in the file. Check that it was filled in from the report template, with each task "
        "starting with a heading like “## T001”.",
    "這份回報是第 {} 版的格式,比這個 Argus 認得的(第 {} 版)新;看得懂的欄位照常處理,看不懂的會略過。"
    "更新 Argus 之後再匯入一次可以讀到全部。":
        "This report uses format version {0}, newer than the version this Argus knows ({1}). Known fields are "
        "processed as usual and unknown ones are skipped. Update Argus and import again to read everything.",
    "這份回報是舊版(第 {} 版)的格式,沒有「開工確認」「修改前後」這些欄位;結論與理由照常處理。下一批請用新的回報範本。":
        "This report uses an old format (version {0}) without the start confirmation and before/after fields. "
        "Results and reasons are processed as usual. Use the new report template for the next batch.",
    "回報裡混了 {} 個批次的任務:{}。": "The report mixes tasks from {0} batches: {1}.",
    # decode_report:檔案的編碼
    "回報檔裡有 {} 個位元組不是 UTF-8,那幾個字變成了「�」;其餘照常讀。":
        "{0} byte(s) in the report are not UTF-8 and show as “�”; the rest is read as usual.",
    "回報檔不是 UTF-8,是用 Big5(cp950)讀的;下次請代理存成 UTF-8。":
        "The report is not UTF-8, so it was read as Big5 (cp950). Next time ask the agent to save it as UTF-8.",
    "回報檔裡有讀不懂的字元(不是 UTF-8 也不是 Big5),那些字變成了「�」;請代理重新存成 UTF-8。":
        "The report has unreadable characters (neither UTF-8 nor Big5), shown as “�”. Ask the agent to save it again as UTF-8.",
    # verify:回報說已修正
    "回報說已修正,但 {} 和上一次檢測時一模一樣,代理列出的其他檔案也沒有改;而上一次檢測時這個問題還在。":
        "Reported as fixed, but {0} is exactly as it was at the last scan, and the other files the agent listed "
        "did not change either; the issue was still there at the last scan.",
    "回報說已修正,但檔案裡被標記的那一行沒有改變。退回下一輪。":
        "Reported as fixed, but the flagged line in the file has not changed. Sent back to the next round.",
    "{}但證據不足:{}。先重新檢測;問題還在的話,下一輪請代理補上。":
        "{0} But evidence is missing: {1}. Scan again first; if the issue is still there, ask the agent to add it next round.",
    "但證據不足:{}。先重新檢測;問題還在的話,下一輪請代理補上。":
        "Evidence is missing: {0}. Scan again first; if the issue is still there, ask the agent to add it next round.",
    "{}證據齊全(根本原因、怎麼改、修改的檔案、測試)。重新檢測後問題消失才算修好。":
        "{0} The evidence is complete (root cause, fix, changed files, tests). It counts as fixed only if the issue "
        "is gone after the next scan.",
    "證據齊全(根本原因、怎麼改、修改的檔案、測試)。重新檢測後問題消失才算修好。":
        "The evidence is complete (root cause, fix, changed files, tests). It counts as fixed only if the issue "
        "is gone after the next scan.",
    # verify:誤報、接受風險、不值得修改
    "回報說是{},但理由太短或沒寫(至少 {} 個字),不採用。":
        "Reported as {0}, but the reason is missing or too short (at least {1} characters), so it is not accepted.",
    "這是嚴重或高風險的問題,不能用「不值得修改」結案。請修正;真的不修的話改填「接受風險」,由使用者決定。":
        "This is a critical or high-risk issue and cannot be closed as not worth fixing. Fix it; if it really will "
        "not be fixed, report it as an accepted risk so the user decides.",
    "問題成立但不影響功能,而且修改的風險比好處大:標記為不值得修改並結案,之後不再派工。理由會寫進標記與稽核紀錄。":
        "The issue is real but does not affect behaviour, and changing it is riskier than it is worth: marked as "
        "not worth fixing and closed, and it will not be handed out again. The reason goes into the mark and the audit log.",
    "理由夠具體,標記為{}。理由會寫進標記與稽核紀錄。":
        "The reason is specific enough; marked as {0}. The reason goes into the mark and the audit log.",
    # verify:其他
    "這次檢測的問題清單裡已經沒有這個指紋(可能已經重新檢測過、修好了)。":
        "This fingerprint is no longer in this scan's findings (it may already have been rescanned and fixed).",
    "這次檢測的問題清單裡沒有這個指紋,沒有處理。": "This fingerprint is not in this scan's findings, so it was not processed.",
    "這個問題已經被標記過,這次不更動。": "This finding is already marked; it is left unchanged.",
    "代理沒有處理這個問題(說明:{}),退回下一輪。":
        "The agent did not handle this issue (note: {0}); sent back to the next round.",
    "代理沒有處理這個問題,退回下一輪。": "The agent did not handle this issue; sent back to the next round.",
    # review_claims:AI 複核
    "AI 複核失敗({}),維持原本的判斷。": "The AI check failed ({0}); the original result stands.",
    "AI 同意:{}": "AI agrees: {0}",
    "AI 不同意:{}": "AI disagrees: {0}",
    "AI 認為這個改法沒有處理到問題的成因,退回下一輪。":
        "The AI thinks this change does not address the cause of the issue; sent back to the next round.",
    "AI 認為這個理由不成立,不標記,退回下一輪。":
        "The AI thinks this reason does not hold; not marked, sent back to the next round.",
    "AI 檢查了 {} 個回答:認為有解決(或理由成立){} 個,認為沒有 {} 個。":
        "The AI checked {0} answer(s): {1} solved (or the reason holds), {2} not.",
    # Backend.load_fix_report:對話框上方的提醒
    "讀不到檔案:{}。請確認選的是代理填好的回報檔(.md)。":
        "Could not read the file: {0}. Check that you picked the report the agent filled in (.md).",
    "這份回報的批次編號 {} 不是從這個專案匯出的,請確認沒有拿錯檔案。":
        "The batch ID {0} in this report was not exported from this project. Check that it is the right file.",
    "這是第 {} 輪的回報,不是最新一批(第 {} 輪)。": "This is the report for round {0}, not the latest batch (round {1}).",
    "檔名不是工作單指定的「{}」。批次編號對得上,照常處理;下次請代理照指定的檔名存。":
        "The file name is not “{0}” as the worksheet asked. The batch ID matches, so it is processed as usual; "
        "next time ask the agent to save it under that name.",
    "回報沒有填「開工確認」:看不出代理是在你回覆「開始」之後才動手的。下次請代理先回覆開工確認、等你說開始。":
        "The report has no start confirmation, so there is no sign the agent waited for your go-ahead. Next time have "
        "the agent send the start confirmation first and wait for you to say start.",
    "{} 個說「已修正」的任務在 git 裡找不到對應的提交({});可能是合在別的提交裡,看一下修改的檔案。":
        "{0} task(s) reported as fixed have no matching commit in git ({1}); they may be part of another commit, "
        "so check the changed files.",
}

FIXREPORT_PARTS: dict[str, str] = {
    # _verify_fixed 開頭的那一句
    "{} 沒有改,但代理改了 {}。": "{0} is unchanged, but the agent changed {1}.",
    "檔案改過了;被標記的那一行還在(修改可能在同一個函式的別處)。":
        "The file changed; the flagged line is still there (the fix may be elsewhere in the same function).",
    "檔案已經不在(被刪除或搬走)。": "The file is gone (deleted or moved).",
    "被標記的那一行已經改了。": "The flagged line has changed.",
    "檔案改過了。": "The file changed.",
    "這個問題沒有可以比對的程式片段。": "This issue has no code snippet to compare against.",
    # evidence_gaps:缺的證據(頓號分開好幾個)
    "沒有寫怎麼改": "how it was fixed",
    "沒有寫根本原因": "the root cause",
    "沒有測試結果": "test results",
    "沒有列出修改的檔案": "the list of changed files",
    "修改的檔案沒有包含 {}": "the changed files do not include {0}",
    # 句子裡的結論名稱(STATUSES)
    "誤報": "a false positive",
    "接受風險": "an accepted risk",
    "不值得修改": "not worth fixing",
}

# 修改紀錄裡工具寫的句子(第 37 代):套用後的決定(fixloop.reply_text、apply_entries、Backend._apply_chunk)、
# 重新檢測的結果(fixloop.rescan_entries)、AI 不同意時給代理的回覆(fixreport.review_claims)。
# 英文的修改包附上「前幾輪的紀錄」時用(sentences.fix_history_text);值本身是 FIXREPORT 的句子時一起換。
FIXLOOP: dict[str, str] = {
    "採用:{}": "Accepted: {0}",
    "上一輪的回答不採用:{} 請重新處理,並在回報寫出證據。":
        "Last round's answer was not accepted: {0} Please handle it again and give evidence in the report.",
    "上一輪的回答不採用: 請重新處理,並在回報寫出證據。":
        "Last round's answer was not accepted. Please handle it again and give evidence in the report.",
    "上一輪的回答不採用。{}": "Last round's answer was not accepted. {0}",
    "上一輪沒有處理這個問題,這一輪請處理。做不到的話,在理由寫出卡在哪裡。":
        "This issue was not handled last round; please handle it this round. If it cannot be done, write in the "
        "reason where you are stuck.",
    "已收到修改,等重新檢測確認。證據不足:{},下一輪請補上。":
        "Change received; waiting for a rescan to confirm it. Missing evidence: {0}; please add it next round.",
    "已收到修改,等重新檢測確認。": "Change received; waiting for a rescan to confirm it.",
    "重新檢測(第 {} 次檢測)後問題還在。{}": "After the rescan (scan {0}) the issue is still there. {1}",
    "重新檢測(第 {} 次檢測)後問題還在。": "After the rescan (scan {0}) the issue is still there.",
    "重新檢測後問題還在。上一輪的修改沒有解決它,請找出真正的成因再改一次。":
        "After the rescan the issue is still there. Last round's change did not solve it; find the real cause and "
        "change it again.",
    "重新檢測後問題消失,已解決。": "After the rescan the issue is gone; resolved.",
    "代理建議接受這個風險(理由:{})。要不要接受由你決定:同意的話在這個問題的詳細內容按「接受這個風險」;"
    "不同意就寫延伸指示,下一輪請代理修。":
        "The agent suggests accepting this risk (reason: {0}). Accepting it is your decision: if you agree, press "
        "“Accept this risk” in this finding's details; if not, write a follow-up instruction and the agent fixes it "
        "next round.",
    # 派工(fixloop.task_entries)、確認要處理(Backend.confirmReference)、卡住時的決定(Backend.resolveStuck)
    "第 {} 輪派工(批次 {})": "Round {0} assigned (batch {1})",
    "第 {} 輪派工": "Round {0} assigned",
    "使用者確認這個推測要處理,列入待處理。": "The user confirmed this suspected issue should be handled; it is now to do.",
    "{}。已經 {} 輪沒有解決。代理的建議:{}({})": "{0}. Not solved after {1} rounds. The agent's advice: {2} ({3})",
    "{}。已經 {} 輪沒有解決。代理的建議:{}": "{0}. Not solved after {1} rounds. The agent's advice: {2}",
    "已經 {} 輪沒有解決。代理的建議:{}({})": "Not solved after {0} rounds. The agent's advice: {1} ({2})",
    "已經 {} 輪沒有解決。代理的建議:{}": "Not solved after {0} rounds. The agent's advice: {1}",
    # 匯入回報時替代理標記的理由(Backend._apply_chunk;標記清冊的「理由」欄)
    "AI 代理的修改回報({}):{}({})": "The AI agent's fix report ({0}): {1} ({2})",
    "AI 代理的修改回報({}):{}": "The AI agent's fix report ({0}): {1}",
    "請換一個做法,並在回報寫出這次和上次不同的地方。":
        "Try a different approach, and write in the report what is different from last time.",
}

# 對話框上的短標籤:代理的結論(STATUSES)與建議(ADVICE);「代理說:未處理」這種地方用
LABELS: dict[str, str] = {
    "已修正": "Fixed", "誤報": "False positive", "接受風險": "Accepted risk", "不值得修改": "Not worth fixing",
    "未處理": "Not handled",
    "繼續修改": "Keep fixing", "需要你決定": "Needs your decision", "建議接受風險": "Suggests accepting the risk",
    "建議標記誤報": "Suggests marking as false positive", "需要重新設計": "Needs a redesign", "做不到": "Cannot be done",
    "代理沒有寫建議": "The agent gave no advice",
}

# 一個問題現在的狀態(fixloop.state_of 的 waiting、PHASE_LABELS、RESOLUTION_LABELS):修改流程的報表、
# 追蹤總表、修改結果報告用(第 37 代);也包含上面的結論與建議標籤,修改紀錄的句子裡引用時一起換
FIXSTATE: dict[str, str] = {
    **LABELS,
    "還沒派工": "Not assigned yet", "等代理回報": "Waiting for the agent's report",
    "等重新檢測(證據不足)": "Waiting for a rescan (not enough evidence)", "等重新檢測": "Waiting for a rescan",
    "等套用": "Waiting to be applied",
    "已擱置({} 輪沒解決,等你決定)": "Parked (rounds unsolved: {0}; waiting for your decision)",
    "已寫延伸指示,等匯出": "Follow-up instruction written, waiting for export",
    "需要延伸({} 輪沒解決)": "Needs follow-up (rounds unsolved: {0})", "需要延伸": "Needs follow-up",
    "待處理": "To do", "修改中": "Being fixed", "已解決": "Resolved", "已修好": "Fixed",
}

# outcome_text 的字(改了、怎麼改、理由、測試,與中間的分隔)
OUTCOME = ("Changed ", "How: ", "Reason: ", "Tests: ", "; ")

DIALOG: dict[str, str] = {
    # 信任專案(Backend.TRUST_REASONS)
    "實測以上的檢測方式會在專案的副本裡實際執行它的函式(行為基準、壓力測試),有設定的話也會執行專案自己的測試。":
        "Live scans and above run the project's functions in a copy of the project (behaviour baseline, stress tests), "
        "and the project's own tests too if set up.",
    "測試頁會在專案的副本裡實際執行你選的函式。": "The Tests page runs the functions you choose in a copy of the project.",
    "功能地圖會在另一個行程裡載入專案自己的 QML 介面;QML 裡可以寫 JavaScript,載入時就會執行。":
        "The feature map loads the project's own QML interface in a separate process; QML can contain JavaScript, "
        "which runs when it loads.",
    # AI 測試連線(maintenance.test_ai、test_other)
    "正在測試…": "Testing…",
    "現在是離線模式,不連 {}。": "Offline mode is on, so {0} is not contacted.",
    "{} 拒絕了這把金鑰(HTTP {})。請確認金鑰沒有貼錯、也還有效。":
        "{0} rejected this key (HTTP {1}). Check that the key was pasted correctly and is still valid.",
    "{} 回應 HTTP {}。請確認網址:{}": "{0} answered HTTP {1}. Check the address: {2}",
    "連不上 {}({}):{}。請確認網址與網路連線,或稍後再試。":
        "Could not reach {0} ({1}): {2}. Check the address and the network connection, or try again later.",
    "連上了 {},金鑰可以使用。": "Connected to {0}; the key works.",
    "還沒有選 AI。": "No AI is selected yet.",
    "連不上 Ollama({})。請確認 Ollama 已啟動。": "Could not reach Ollama ({0}). Check that Ollama is running.",
    "連上了,但沒有 {} 這個模型。已下載的:{}。": "Connected, but there is no model named {0}. Downloaded: {1}.",
    "連上了,模型 {} 可以使用。": "Connected; model {0} is ready.",
    "測試失敗:{}。改好之後再按一次「測試連線」。": "Test failed: {0}. Fix it, then press Test connection again.",
    "金鑰可以用;但 {} 不在這個帳號可以用的模型清單裡,請換一個模型。":
        "The key works, but {0} is not in the models this account can use. Pick another model.",
    "金鑰可以用(只查了模型清單,沒有產生費用)。": "The key works (only the model list was checked; no cost).",
    "不認得的 AI:{}": "Unknown AI: {0}",
}

# DIALOG 句子裡的值(測試失敗的原因、沒有選模型)
DIALOG_PARTS: dict[str, str] = {
    "金鑰不對或已失效,請重新貼上金鑰": "the key is wrong or has expired; paste the key again",
    "連不上 Anthropic,請確認網路與防火牆": "could not reach Anthropic; check the network and firewall",
    "{},請稍後再試": "{0}; try again later",
    "(未選)": "(none selected)",
    "沒有": "none",
}

# 修改紀錄的時間軸(問題說明、進度圖點開的說明):工具寫的決定與重新檢測的句子(fixloop.reply_text、apply_entries、
# rescan_entries;R3-1)。值本身是一句工具的話時(採用的理由、前一則回覆)再照這張表與 FIXREPORT 換;代理或 AI 寫的照原文。
LOOP: dict[str, str] = {
    "採用:{}": "Accepted: {0}",
    "上一輪的回答不採用:{} 請重新處理,並在回報寫出證據。":
        "The last answer was not accepted: {0} Please work on it again and give the evidence in the report.",
    "上一輪的回答不採用: 請重新處理,並在回報寫出證據。":
        "The last answer was not accepted. Please work on it again and give the evidence in the report.",
    "上一輪沒有處理這個問題,這一輪請處理。做不到的話,在理由寫出卡在哪裡。":
        "The last round did not handle this finding. Please handle it this round; if you can't, say in the reason where you are stuck.",
    "已收到修改,等重新檢測確認。": "Fix received; waiting for a rescan to confirm it.",
    "已收到修改,等重新檢測確認。證據不足:{},下一輪請補上。":
        "Fix received; waiting for a rescan to confirm it. Missing evidence: {0}. Please add it next round.",
    "重新檢測後問題還在。上一輪的修改沒有解決它,請找出真正的成因再改一次。":
        "Still there after the rescan. The last fix did not solve it; find the real cause and fix it again.",
    "重新檢測後問題消失,已解決。": "Gone after the rescan: resolved.",
    "重新檢測(第 {} 次檢測)後問題還在。": "Still there after the rescan (scan {0}).",
    "重新檢測(第 {} 次檢測)後問題還在。{}": "Still there after the rescan (scan {0}). {1}",
    # 卡住的問題的狀態(fixloop.state_of 的 waiting;固定的狀態在 ui/i18n/backend_<語言>.json)
    "需要延伸({} 輪沒解決)": "Needs follow-up (unresolved for {0} rounds)",
    "已擱置({} 輪沒解決,等你決定)": "Parked (unresolved for {0} rounds, awaiting your decision)",
}
