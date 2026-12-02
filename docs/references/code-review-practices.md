# 參考:GitHub 上公開的程式碼審查方法

整理 GitHub 上公開的程式碼審查 skill 與方法,把經過考驗的做法用在 Argus 裡。
做法:只在網路上閱讀它們公開的說明與程式,用自己的話整理方法,再在 Argus 裡重新實作。
不下載、不安裝、不執行外部的 skill 檔案。採用的方法在這裡與程式的註解裡註明出處。

## 讀過的來源

| 來源 | 授權 | 讀到的內容 |
| --- | --- | --- |
| [anthropics/claude-code-security-review](https://github.com/anthropics/claude-code-security-review) | MIT | README、`claudecode/findings_filter.py`、`claudecode/prompts.py` |
| [awesome-skills/code-review-skill](https://github.com/awesome-skills/code-review-skill) | MIT | README(SKILL.md 當時讀不到) |
| [Google eng-practices:What to look for in a code review](https://google.github.io/eng-practices/review/reviewer/looking-for.html) | 頁面沒有寫授權(來源倉庫另有授權) | 全文 |
| [feiskyer/claude-code-settings](https://github.com/feiskyer/claude-code-settings) 的 github-review-pr | MIT | README(SKILL.md 當時讀不到) |
| sickn33/antigravity-awesome-skills 的 code-review-checklist | 程式 MIT、文字 CC BY 4.0(各 skill 各自授權) | 當時讀不到 |
| anthropics/claude-code 的 code-review plugin | 未確認 | 當時讀不到;搜尋結果寫的是 0–100 信心、80 分以上才回報、四個並行的審查代理 |

## 值得採用的方法(依效益排序)

1. **確定性的雜訊預篩**(security-review 的 findings_filter):
   - 送給 AI 確認之前,先把常見的誤報類別篩掉,並記下原因;
   - 依檔案類型限定:記憶體安全只對 C/C++,SSRF 在 HTML 不算;
   - 類別:阻斷服務、資源耗盡、速率限制、資源沒有關閉、開放重新導向、正規表示式注入、文件裡的內容。
2. **每個問題的信心分數帶與門檻**(security-review 的 prompts):
   - 0.9 以上:確定、可以重現的攻擊路徑;
   - 0.8–0.9:清楚的已知寫法;
   - 0.7–0.8:要特定條件才成立;
   - 0.7 以下:不回報。
   AI 確認失敗時,不能當成高信心(security-review 的預設會保留並給滿分,這一點不採用)。
3. **AI 回報資安問題必須附攻擊情境與修法**(security-review 的輸出格式):沒有具體攻擊情境的不算數。
4. **先找專案自己的安全寫法,再找偏離的地方**(security-review 的三階段):專案已經有檢查與清理的函式,新的程式卻沒有用,就是一種問題。
5. **說清楚審查的範圍**(Google:沒看完要說明看了哪些):這次哪些檔案有 AI 看過、哪些沒有。
6. **審查的面向清單**(Google):設計、功能、複雜度(過度設計、還用不到的功能)、測試(程式壞掉時測試會不會失敗)、命名、註解說明為什麼、文件、一致性、看完整個檔案,也要提出做得好的地方。
7. **反方挑戰者要引用檔案與行號、原文**(github-review-pr):挑戰時重新讀程式碼,不能憑印象。
8. **依語言載入清單**(code-review-skill):只把這次用到的語言的審查重點放進 AI 的指示,指示比較短。
9. **審查意見的標籤**(code-review-skill、Google 的 Nit):必須修、應該修、小地方(nit)、建議、做得好。和風險的嚴重程度分開。

## Argus 已經有的

反方審查(深度檢測)、可信度分級(看證據的種類)、只檢查異動、提示注入防護、
資料流追蹤(外部輸入到危險操作)、植入問題的測試(驗證測試抓不抓得到)。

## 補齊

第一次整理時有兩個來源只讀到 README,而且只挑了適合自動化的方法。之後把四個來源完整讀過,補上缺口:

| 來源 | 讀過的檔案 | 補進 Argus 的 |
| --- | --- | --- |
| anthropics/claude-code-security-review(MIT) | `claudecode/prompts.py`、`claudecode/findings_filter.py`、LICENSE | 預篩補齊篩選程式的全部比對字;提示的「不要回報」清單做成兩類預篩(機密存在磁碟、一般欄位缺少輸入驗證)並寫進 AI 提示;AI 提示列出要看的五類資安問題(提示版本 review-v4) |
| Google eng-practices(CC-BY 3.0) | looking-for、comments 兩頁、LICENSE | 審查面向補上風格、一致性、每一行、脈絡、好的寫法(共 13 項);意見標籤加上「可以考慮」(Optional)與「參考」(FYI) |
| awesome-skills/code-review-skill(MIT) | SKILL.md、security-review-guide、python、typescript、java、go、csharp、php、ruby、c、cpp、react、common-bugs-checklist、LICENSE | 各語言的 AI 審查重點補齊並新增 PHP、Ruby、C、C++、React;改超過 400 行時提醒分批審 |
| feiskyer/github-review-pr(MIT) | SKILL.md、LICENSE | AI 審查附上專案自己的規範(CLAUDE.md、AGENTS.md…);AI 提示加上「linter 會抓到的不要報」;可信度頁列出 AI 的問題每一關篩掉幾個 |

### 沒有做成自動檢查的(是給人做的流程,或 Argus 不適用)

- Google:回應審查意見的態度、審查速度、怎麼寫意見(評論程式而不是人)——是人和人之間的流程。
- awesome-skills:看 PR 描述與 CI 狀態、最後選「核准、留言、要求修改」——Argus 不是 PR 平台。
- feiskyer:七個平行審查代理、看過去 PR 的意見、git blame、跨位置的一致性義務、發布到 GitHub 的流程——需要 GitHub 的 PR 與歷史,Argus 是本機檢測。信心 0–100 與 P0–P3 兩個分數:Argus 已經有信心分數與嚴重度,沒有另外加一套。
- security-review:只審 PR 新增的程式——Argus 有「只檢查異動」可以選。
