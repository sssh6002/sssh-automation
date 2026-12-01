---
name: nss-publish-gate
description: Use when sssh-automation (or a branch of it) posts announcements to the school website (NSS SiteServer, sssh.tp.edu.tw) and posting fails — log says 「發布後表單仍在」, a side panel shows 「存檔前建議先修正」 with 無障礙 or 個資審查 items, or STOP happens right after 「即將對真實校網發佈公告」. Also use when touching document_closure_post_web posting (_submit_announcement, _body_to_html, attachments) or when emoji, long URLs, attachment names like xxx_ATTCH1.pdf, or multiple attachments behave oddly on the school site.
---

# NSS 校網發布前檢查（無障礙＋個資審查）

## 核心

2026-12 起校網按「發布」會先跑一道關卡（`window.ctPublishGate`）:無障礙檢查＋個資審查。
有任何提醒就跳出右側面板（「重新檢查／先不存檔／仍要存檔」），**不存檔**。
`document_closure_post_web._submit_announcement` 不認得這個面板 —— 按完發布 `time.sleep(3)`
後看到標題框還在，就只印 `發布後表單仍在`，看不出原因。

**修法放在呼叫端，不改 `document_closure/`**（那是原作者的，多個分支共用）:
`scripts/nss_publish_fixes.py` 的 `all_fixes()` 在呼叫期間換掉三個模組屬性、用完還原。

## 校網會擋什麼（2026-12-01 直接打校網檢查 API 實測）

| 判準 | 擋（必改） | 過 | 處理 |
|---|---|---|---|
| 1.1.1-K 文字中的表情符號沒有替代說明 | 裸的 🎯；`<span role="img" aria-label>`；`aria-hidden="true"`；**同一則漏一個就整則擋** | `<span title="對象">🎯</span>` | `emoji_alt.add_titles`:每個都包 title。小標旁的念小標名，其餘念「項目」 |
| 2.4.4-B 連結文字是過長的網址 | 網址當連結文字，36 字 | 32 字以下；說明文字；只寫網域；**純文字網址（不是連結）也過** | `link_text.readable_links`:說明當連結（上一行「…：」、同行冒號前、表格左欄、小標），都沒有才用網域 |
| 2.4.4-A 連結文字看不出是什麼檔案 | 附件名稱 `29983120_..._ATTCH1.pdf` | 「實施計畫（PDF）」 | `web_attach.display_names`:公文「附件：」那行 → 括號裡看得懂的原檔名 → 「活動名 附件N（格式）」 |
| 個資審查 | **只提醒、不算必改**，但一樣會跳面板擋住自動化 | 市話、`.edu.tw`／`.gov.tw` 信箱不算；姓名＋手機、身分證字號才算 | `web_gate.yaml`「個資誤判規則」:回原文看被抓到的字的前後文，**每一處**都符合誤判規則才代按；其餘等人按 |
| 個資審查讀不懂附件（.odt） | 「判斷不出這個檔案的類型，沒有檢查內容」 | — | `web_gate.yaml` 列的格式、本機掃過沒有手機／身分證 → 代按一次「仍要存檔」 |

## 表單的兩個坑（原本那支會中）

1. **多個附件只剩第一個。** 原本那支一次 `send_keys` 多檔後，刪掉「file 欄是空的」列 ——
   但校網多檔時第 2 列以後 file 欄本來就空（檔在站台的 `rawData.attachs` 裡），於是一起被刪。
   一次塞多檔還會讓兩列拿到**同一個 id**（毫秒時間戳），名稱填錯列。
   → `web_attach.upload`:一次加一個檔、名稱寫進 `rawData.attachs[].name`（照 `ori_name` 對）、讀回來驗。
2. **附件是「按發布才上傳」**，個資審查在伺服器那份上跑、每次重檢、不吃快取。
   → `site_gate.wait_after_publish`:按完發布等到表單關掉（預設 120 秒），面板跳出來就把
   `aside.nss-a11y-panel` 的全文抄進 log，然後:
   - `web_gate.yaml` 允許的那種 → 代按一次「仍要存檔」
   - 其他 → **停在那裡等承辦人自己在那個 Chrome 視窗按**（`HUMAN_TIMEOUT` 180 秒）。
     按「仍要存檔」＝成功、接著下一筆；按「先不存檔」（面板收起、表單還在）或逾時＝停下。

   個資審查**誤判很常見**:公司名被切成人名（「樂益文創股份有限公司」→「樂益文」）、
   報名分組的「出生年為 2016 年至 2021 年」被當成出生日期、主辦單位的 gmail 聯絡信箱被當個人信箱。
   `site_gate.overridable` 會把面板解析成卡（卡數要等於「個資審查 N 個」），回內文與附件原文
   （pdf／odt／docx／txt）找每個被抓到的字，**每一處**都要符合 `web_gate.yaml` 的某條誤判規則
   （`緊接在後`／`前面 N 字內有`／`前後 N 字內有`），「永不代按的個資類型」（手機、身分證…）一律不放行，
   最後再本機掃一次手機／身分證字號。任何一步不確定 → 等人按。
   **加規則要保守**:規則一寬，真的個資也會被放行公開。新遇到的誤判樣子，先等人按，看過原文再加一條。

## 安裝到你的分支

1. 把 `scripts/` 裡的 `.py` 和 `web_gate.yaml` 複製到專案根目錄（跟 `document_closure/` 同層）。
2. 找到你的分支**呼叫 `maybe_post_announcement` 的地方**，包起來:
   ```python
   import nss_publish_fixes
   with nss_publish_fixes.all_fixes():
       for d in 要貼的目錄:
           if not maybe_post_announcement(driver, d):
               break                     # 逐筆失敗即中止
   ```
   上游 main 的呼叫點只有兩個（分支可能另有自己的批次腳本，`git grep -n "maybe_post_announcement(\|_submit_announcement("` 找）:
   | 呼叫點 | 誰在用 | 怎麼包 |
   |---|---|---|
   | `scripts/post_announcement.py`（手動 CLI，直接呼叫 `_submit_announcement`） | 手動補貼 | 把那次呼叫包進 `all_fixes()` |
   | `document_closure/document_closure.py` 的 `maybe_post_announcement(driver, closure_target)`（`py main.py 3` 結案存查） | **無人工確認、直接貼校網** | 這在 `document_closure/` 裡 —— **不要改**，先問負責那條路徑的人怎麼處理。沒套修正的話這條路照樣會被擋 |
   先確認你的 log 是從哪一條來的再改。
3. 測試:把 `tests/` 複製到專案的 `tests/nss_publish_gate/`，在根目錄
   `py -m pytest tests/nss_publish_gate -q`。conftest 會把 scripts 與根目錄加進 path。
4. 有自己的預覽畫面（顯示「貼出去會長怎樣」）的話，預覽也要包在 `accessible_html()` 裡，
   並從模組上取 `pw._body_to_html`（先 `from … import _body_to_html` 的名字不會被換到）。

上游 main 的 `_body_to_html(body)` 與分支的 `_body_to_html(body, title)` 都相容。

## 驗證（不發布）

登入校網、開「新增公告」表單後，在瀏覽器 console:

- **只跑關卡、不存檔**:`ctPublishGate.run(() => rawData, null, {el: 模組根元素})`。
  模組 vm 從 `[id^="ct-title-"]` 往上找有 `$data.rawData` 的 `__vue__`。
  回 `true`＝放行；跳面板時讀 `aside.nss-a11y-panel`，按「先不存檔」回 `false`。
- **單條判準**:`POST /nss/a11y/check?path=main&mid=<mid>&sid=<sid>`，body
  `{html, context:{mid, maxLevel:'AA'}}` 或 `{assets:{images:[], files:[{label,url,name}]}, context}`。
  mid 取祖先 class `ct<24 碼>`，sid 取 vm 的 `sid`。個資:`POST /nss/dlp/check/text?…` `{text, minLikelihood:'POSSIBLE'}`。
- **403 權限不足**:登入過期，重新登入就好（不是 API 擋你）。
- 試完按「取消」關表單。**不要按「發布」**。

## 不要做

- 不要改 `document_closure/`。分支間行為會分岔，合併時出鬼故事。
- 不要讓程式自己按「仍要存檔」，除非是 `web_gate.yaml` 明列、而且 `site_gate.overridable` 檢查過的那一種。
  面板上的提醒是要人判斷的；代按就是替承辦人做了判斷。
- 不要只看 log 的 `發布後表單仍在` 就猜原因（等太久？必填欄？）。先讓 `patient_publish` 把面板原文抓下來。
- 不要把表情符號整個拿掉當修法 —— title 就過了，公告照樣好讀。
