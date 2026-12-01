"""讓 document_closure_post_web 貼校網時過得了 NSS 校網「發布前檢查」（無障礙＋個資審查）。

**不改 document_closure/ 任何一行**:只在呼叫期間換掉幾個模組屬性，用完還原。
用法（包住你呼叫 maybe_post_announcement 的地方）:

    import nss_publish_fixes
    from document_closure.document_closure_post_web import maybe_post_announcement

    with nss_publish_fixes.all_fixes():
        for d in 要貼的目錄:
            if not maybe_post_announcement(driver, d):
                break          # 逐筆失敗即中止

三個掛勾（all_fixes 依正確順序全部套上）:
  accessible_html   內文 HTML:表情符號包 title（1.1.1-K）、長網址連結改說明（2.4.4-B）
  own_attachments   附件改由這裡上傳:看得懂的名稱（2.4.4-A）、多個附件不再只剩第一個
  patient_publish   按「發布」後等表單真的關掉；跳出檢查面板就把原文印出來
                    （web_gate.yaml 允許的那種才代按「仍要存檔」）

上游 main（_body_to_html(body)）與分支（_body_to_html(body, title)）都適用。
"""
import contextlib
import os


def _pw():
    from document_closure import document_closure_post_web as pw
    return pw


@contextlib.contextmanager
def accessible_html():
    """貼出去的內文 HTML 先修掉校網會擋的兩條:長網址當連結文字、表情符號沒有替代說明。"""
    import emoji_alt
    import link_text
    pw = _pw()
    real = pw._body_to_html
    default = emoji_alt.default_title()

    def patched(*a, **kw):
        # 連結先換（說明裡的表情符號留到下一步一起包）
        return emoji_alt.add_titles(link_text.readable_links(real(*a, **kw)), default)

    pw._body_to_html = patched
    try:
        yield
    finally:
        pw._body_to_html = real


@contextlib.contextmanager
def own_attachments():
    """附件改由這裡上傳、命名、讀回來驗。對不上就丟例外 → 原本那支印 STOP、不發布。

    叫原本那支時把附件拿掉（它就不上傳、也不刪列）；它按「發布」前一定會呼叫
    `_read_board_name`，在那裡上傳。原因見 web_attach.py。
    """
    import web_attach
    pw = _pw()
    real_submit, real_board = pw._submit_announcement, pw._read_board_name
    pending = {}

    def patched_submit(driver, title, body, attachments=None, *a, **kw):
        pending.clear()
        if attachments:
            pending.update(files=list(attachments), title=title)
        try:
            return real_submit(driver, title, body, None, *a, **kw)
        finally:
            pending.clear()

    def patched_board(driver, *a, **kw):
        if pending.get("files"):
            files = pending.pop("files")
            names = web_attach.display_names(
                os.path.dirname(files[0]), files, pending.get("title"))
            web_attach.upload(driver, files, names)
        return real_board(driver, *a, **kw)

    pw._submit_announcement, pw._read_board_name = patched_submit, patched_board
    try:
        yield
    finally:
        pw._submit_announcement, pw._read_board_name = real_submit, real_board


@contextlib.contextmanager
def patient_publish(timeout=120):
    """按「發布」後等表單真的關掉（不是固定 3 秒）；跳出檢查面板就印出面板原文。

    原本那支按完發布用 driver.find_elements('[id^="ct-title-"]') 判成敗。這裡在
    `_read_board_name` 裡替**這個 driver** 換掉那一次查詢:先等，再照實回答。
    只有 web_gate.yaml 允許的提醒才代按「仍要存檔」（且先在本機掃過那個檔）。
    ⚠️ 要在 own_attachments() **之後**進入（包在它外層才看得到原本的附件清單）。
    """
    import site_gate
    pw = _pw()
    real_board, real_submit = pw._read_board_name, pw._submit_announcement
    armed, current = [], {"files": [], "body": ""}
    rules = site_gate.load_rules()

    def patched_submit(driver, title, body, attachments=None, *a, **kw):
        current["files"] = list(attachments or [])
        current["body"] = body or ""
        try:
            return real_submit(driver, title, body, attachments, *a, **kw)
        finally:
            current["files"], current["body"] = [], ""

    def decide(text):
        return site_gate.overridable(text, rules, current["files"], body=current["body"])

    def patched_board(driver, *a, **kw):
        name = real_board(driver, *a, **kw)
        real_find = driver.find_elements

        def find_elements(by, sel, *aa, **kk):
            if sel == site_gate.TITLE_SEL:
                driver.find_elements = real_find
                status, text = site_gate.wait_after_publish(
                    driver, timeout=timeout, decide=decide)
                site_gate.report(status, text, f" {timeout} 秒")
            return real_find(by, sel, *aa, **kk)

        driver.find_elements = find_elements
        armed.append((driver, real_find))
        return name

    pw._read_board_name, pw._submit_announcement = patched_board, patched_submit
    try:
        yield
    finally:
        pw._read_board_name, pw._submit_announcement = real_board, real_submit
        for driver, real_find in armed:
            try:
                driver.find_elements = real_find
            except Exception:
                pass


@contextlib.contextmanager
def all_fixes(timeout=120):
    """三個掛勾照正確順序套上:內文 → 附件 → 發布後等待。"""
    with accessible_html(), own_attachments(), patient_publish(timeout=timeout):
        yield
