"""all_fixes() 套在真的 document_closure_post_web 上（上游 main 與分支都要能用）。"""
import re

import nss_publish_fixes as fx


def _pw():
    from document_closure import document_closure_post_web as pw
    return pw


def test_body_html_gets_every_emoji_wrapped_upstream_style():
    """上游 main 的 _body_to_html(body) 只收內文、一行一個 <p>。"""
    import emoji_alt
    body = "📝【公告內容】\n臺北市辦理。\n🎯【對象】\n教師及學生。\n📅活動期程：1月15日"
    with fx.all_fixes():
        out = _pw()._body_to_html(body)
    left = emoji_alt.find_emoji(re.sub(r"<[^>]+>", "",
                                       re.sub(r'<span title="[^"]+">.*?</span>', "", out)))
    assert left == []
    assert '<span title="公告內容">📝</span>' in out
    assert '<span title="對象">🎯</span>' in out


def test_everything_restored_after_use():
    pw = _pw()
    before = (pw._body_to_html, pw._submit_announcement, pw._read_board_name)
    with fx.all_fixes():
        assert pw._body_to_html is not before[0]
        assert pw._submit_announcement is not before[1]
        assert pw._read_board_name is not before[2]
    assert (pw._body_to_html, pw._submit_announcement, pw._read_board_name) == before


def test_flow_order_upload_then_wait(monkeypatch):
    """原本那支的順序:填表 → _read_board_name → 按發布 → 3 秒後 find_elements 標題框。
    套上之後:附件在 _read_board_name 時上傳；find_elements 那一次改成等到表單關掉。"""
    import web_attach
    import site_gate
    pw = _pw()
    log = []

    class Drv:
        def find_elements(self, by, sel):
            log.append(("find", sel))
            return []

        def execute_script(self, js, *a):
            if "GATE_STATE" in js:
                log.append("wait")
                return {"form": False, "drawer": ""}
            return None

    def fake_submit(driver, title, body, attachments=None, *a, **kw):
        log.append(("submit got attachments", attachments))
        pw._read_board_name(driver)
        log.append("click 發布")
        return not driver.find_elements("css selector", site_gate.TITLE_SEL)

    monkeypatch.setattr(pw, "_submit_announcement", fake_submit)
    monkeypatch.setattr(pw, "_read_board_name", lambda driver, default="x": "板")
    monkeypatch.setattr(web_attach, "upload", lambda d, f, n: log.append(("upload", n)))
    monkeypatch.setattr(site_gate.time, "sleep", lambda s: None)
    with fx.all_fixes():
        ok = pw._submit_announcement(Drv(), "【活動】測試活動", "b", ["/x/1_2_ATTCH1.pdf"])
    assert ok is True
    assert log[0] == ("submit got attachments", None)        # 原本那支不碰附件
    assert log[1][0] == "upload"                              # 在按發布前上傳
    assert log[1][1] == {"1_2_ATTCH1.pdf": "測試活動 附件（PDF）"}
    assert log.index("click 發布") < log.index("wait")        # 按了才等
