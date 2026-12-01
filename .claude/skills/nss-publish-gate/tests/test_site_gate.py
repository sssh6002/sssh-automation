"""按「發布」後等表單真的關掉，不是固定 3 秒（校網發布前的檢查要時間）。

2026-12-01 實跑:5 筆貼到第 2 筆（附件是 .odt）停下，log 只寫「發布後表單仍在」。
事後在瀏覽器把同一則（標題＋內文＋同名附件）放進表單、直接跑校網自己的發布關卡
（ctPublishGate.run）→ **放行**，沒有任何問題。校網原始碼寫著:附件是「按發布才
上傳」，檢核在伺服器上的檔案跑、每次重檢、不吃快取 —— 原本那支按完只等 3 秒就判
失敗、關掉分頁，檢查還沒跑完。

所以:按下發布後**等到表單關掉**（最多 timeout 秒）；中途跳出校網的檢查面板就把
面板上寫的原因印出來，讓這一筆停下 —— 不再只說「表單仍在」。
"""
import pytest

import site_gate as sg


class FakeDriver:
    """`steps` 是每次輪詢看到的狀態:'form'（表單還在）、'gone'（關掉了）、
    'drawer:<面板文字>'（跳出檢查面板）。"""

    def __init__(self, steps):
        self.steps = list(steps)
        self.now = self.steps[0]
        self.calls = []

    def _tick(self):
        if len(self.steps) > 1:
            self.steps.pop(0)
        self.now = self.steps[0]

    def execute_script(self, js, *a):
        if "GATE_STATE" in js:
            st = self.now
            self._tick()
            if st == "gone":
                return {"form": False, "drawer": ""}
            if st.startswith("drawer:"):
                return {"form": True, "drawer": st[7:]}
            return {"form": True, "drawer": ""}
        return None

    def find_elements(self, by, sel):
        self.calls.append(sel)
        return ["el"] if self.now != "gone" else []


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    monkeypatch.setattr(sg.time, "sleep", lambda s: None)


def test_waits_until_form_closes():
    drv = FakeDriver(["form", "form", "form", "form", "gone"])
    assert sg.wait_after_publish(drv, timeout=60) == ("closed", "")


def test_drawer_text_is_reported():
    drv = FakeDriver(["form", "drawer:存檔前建議先修正 無障礙 1 個 連結文字看不出是什麼檔案"])
    status, text = sg.wait_after_publish(drv, timeout=60, human_timeout=0)
    assert status == "blocked" and "連結文字看不出是什麼檔案" in text


def test_timeout(monkeypatch):
    clock = iter(range(0, 1000, 5))
    monkeypatch.setattr(sg.time, "time", lambda: next(clock))
    drv = FakeDriver(["form"])
    assert sg.wait_after_publish(drv, timeout=30)[0] == "timeout"


# ── 接到原本那支:它按完發布會用 find_elements 找標題框判成敗 ───────────────

def test_original_check_now_waits(monkeypatch):
    """原本那支按完發布只等 3 秒就 find_elements 標題框。換成等表單真的關掉。"""
    import nss_publish_fixes as pwb
    from document_closure import document_closure_post_web as pw
    drv = FakeDriver(["form", "form", "form", "gone"])

    def fake_submit(driver, title, body, attachments=None, **kw):
        pw._read_board_name(driver)                      # 按發布前一定呼叫
        # 按發布……然後原本那支這樣判:
        still = driver.find_elements("css selector", '[id^="ct-title-"]')
        return not still

    monkeypatch.setattr(pw, "_submit_announcement", fake_submit)
    monkeypatch.setattr(pw, "_read_board_name", lambda driver, default="x": "板")
    with pwb.patient_publish(timeout=60):
        assert pw._submit_announcement(drv, "t", "b") is True


def test_blocked_stays_blocked_and_says_why(monkeypatch, capsys):
    import nss_publish_fixes as pwb
    from document_closure import document_closure_post_web as pw
    drv = FakeDriver(["form", "drawer:個資審查 疑似有手機號碼 0912-345-678"])
    monkeypatch.setattr(sg, "HUMAN_TIMEOUT", 0)

    def fake_submit(driver, title, body, attachments=None, **kw):
        pw._read_board_name(driver)
        return not driver.find_elements("css selector", '[id^="ct-title-"]')

    monkeypatch.setattr(pw, "_submit_announcement", fake_submit)
    monkeypatch.setattr(pw, "_read_board_name", lambda driver, default="x": "板")
    with pwb.patient_publish(timeout=60):
        assert pw._submit_announcement(drv, "t", "b") is False
    assert "疑似有手機號碼" in capsys.readouterr().out


def test_other_lookups_untouched_and_driver_restored(monkeypatch):
    import nss_publish_fixes as pwb
    from document_closure import document_closure_post_web as pw
    drv = FakeDriver(["form"])
    real_find = drv.find_elements

    def fake_submit(driver, title, body, attachments=None, **kw):
        driver.find_elements("css selector", "input.other")       # 發布前的別的查詢
        pw._read_board_name(driver)
        driver.find_elements("css selector", "input.other")       # 不是標題框 → 不等
        return True

    monkeypatch.setattr(pw, "_submit_announcement", fake_submit)
    monkeypatch.setattr(pw, "_read_board_name", lambda driver, default="x": "板")
    with pwb.patient_publish(timeout=60):
        pw._submit_announcement(drv, "t", "b")
    assert drv.find_elements == real_find


# ── 代按「仍要存檔」:只限「個資審查讀不懂 .odt」這一種（web_gate.yaml）───────

ODT_ONLY = ("無障礙\n◀\n1\n個資審查\n▶\n存檔前建議先修正\n圖書館公告\n"
            "無障礙 沒問題　·　個資審查 1 個\n1\n附件與連結\n個資審查\n"
            "附件「無人機教育領航實施計畫（ODT）」沒有檢查到檔案內容："
            "個資檢查判斷不出這個檔案的類型，沒有檢查內容\n"
            "這個附件的內容沒有經過個資檢查，發布前請自己打開確認\n"
            "無人機教育領航實施計畫（ODT）\n重新檢查\n先不存檔\n仍要存檔")
RULES = {"讀不懂內容可代按的附件格式": ["odt"]}


def _odt(tmp_path, text, name="a.odt"):
    import zipfile
    p = tmp_path / name
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("content.xml", f"<office:text><text:p>{text}</text:p></office:text>")
    return str(p)


def test_odt_unreadable_only_is_overridable(tmp_path):
    f = _odt(tmp_path, "聯絡信箱 xxxx@xxxx.tp.edu.tw")
    ok, why = sg.overridable(ODT_ONLY, RULES, [f])
    assert ok, why


def test_not_overridable_when_rule_list_empty(tmp_path):
    f = _odt(tmp_path, "甲")
    assert not sg.overridable(ODT_ONLY, {"讀不懂內容可代按的附件格式": []}, [f])[0]


def test_not_overridable_when_accessibility_issue():
    text = ODT_ONLY.replace("無障礙 沒問題", "無障礙 1 個")
    assert not sg.overridable(text, RULES, [])[0]


def test_not_overridable_when_other_privacy_finding(tmp_path):
    f = _odt(tmp_path, "甲")
    text = ODT_ONLY.replace("個資審查 1 個", "個資審查 2 個")
    assert not sg.overridable(text, RULES, [f])[0]


def test_not_overridable_for_other_formats(tmp_path):
    text = ODT_ONLY.replace("（ODT）", "（DOCX）")
    assert not sg.overridable(text, RULES, [])[0]


def test_local_scan_finds_mobile_in_odt(tmp_path):
    """校網沒掃到的，程式自己掃:有手機號碼就不代按。"""
    f = _odt(tmp_path, "承辦人 王小明 0912-345-678")
    ok, why = sg.overridable(ODT_ONLY, RULES, [f])
    assert not ok and "手機" in why


def test_local_scan_finds_id_number(tmp_path):
    f = _odt(tmp_path, "身分證 A123456789")
    assert not sg.overridable(ODT_ONLY, RULES, [f])[0]


def test_unreadable_local_file_not_overridable(tmp_path):
    p = tmp_path / "broken.odt"
    p.write_bytes(b"not a zip")
    assert not sg.overridable(ODT_ONLY, RULES, [str(p)])[0]


def test_load_rules_from_real_yaml():
    assert "odt" in sg.load_rules()["讀不懂內容可代按的附件格式"]


class ClickDriver(FakeDriver):
    def __init__(self, steps):
        super().__init__(steps)
        self.clicked = 0

    def execute_script(self, js, *a):
        if "CLICK_ANYWAY" in js:
            self.clicked += 1
            self.steps = ["form", "gone"]
            self.now = "form"
            return True
        return super().execute_script(js, *a)


def test_wait_clicks_anyway_when_allowed_then_closes():
    drv = ClickDriver(["form", "drawer:" + ODT_ONLY])
    status, text = sg.wait_after_publish(drv, timeout=60, decide=lambda t: (True, "ok"))
    assert status == "closed" and drv.clicked == 1


def test_wait_never_clicks_twice():
    """代按一次之後面板又跳出來 → 不再按，停下。"""
    class Again(ClickDriver):
        def execute_script(self, js, *a):
            if "CLICK_ANYWAY" in js:
                self.clicked += 1
                self.steps = ["drawer:" + ODT_ONLY]
                self.now = self.steps[0]
                return True
            return FakeDriver.execute_script(self, js, *a)
    drv = Again(["drawer:" + ODT_ONLY])
    status, _ = sg.wait_after_publish(drv, timeout=60, human_timeout=0,
                                      decide=lambda t: (True, "ok"))
    assert status == "blocked" and drv.clicked == 1


def test_wait_does_not_click_when_not_allowed():
    drv = ClickDriver(["drawer:" + ODT_ONLY])
    status, _ = sg.wait_after_publish(drv, timeout=60, human_timeout=0,
                                      decide=lambda t: (False, "no"))
    assert status == "blocked" and drv.clicked == 0


# ── 不能代按的面板:停在那裡等承辦人自己在 Chrome 按（2026-12-01 承辦人要的）──────
#
# 智慧小車那則:個資審查把「樂益文創股份有限公司」切成人名、把「出生年為 2016 年至
# 2021 年」當出生日期 —— 全是誤判，但要看過才知道。程式不能代按，可是原本一看到
# 面板就結束，承辦人根本來不及按。

def test_human_clicks_save_anyway(capsys):
    drv = FakeDriver(["drawer:個資審查 中風險", "drawer:個資審查 中風險", "gone"])
    status, _ = sg.wait_after_publish(drv, timeout=60, human_timeout=60,
                                      decide=lambda t: (False, "要人判斷"))
    assert status == "closed"
    out = capsys.readouterr().out
    assert "仍要存檔" in out and "先不存檔" in out          # 有告訴他要按什麼


def test_human_clicks_dont_save():
    """按「先不存檔」:面板收起來、表單還在 → 停下（不要一直等到逾時）。"""
    drv = FakeDriver(["drawer:個資審查 中風險", "form", "form", "form", "form"])
    status, text = sg.wait_after_publish(drv, timeout=60, human_timeout=60,
                                         decide=lambda t: (False, "要人判斷"))
    assert status == "declined" and "中風險" in text


def test_recheck_flicker_is_not_a_decline():
    """按「重新檢查」面板會閃一下 —— 只消失一下不算「先不存檔」。"""
    drv = FakeDriver(["drawer:甲", "form", "drawer:甲", "gone"])
    status, _ = sg.wait_after_publish(drv, timeout=60, human_timeout=60,
                                      decide=lambda t: (False, "要人判斷"))
    assert status == "closed"


def test_human_never_answers(monkeypatch):
    clock = iter(range(0, 10000, 7))
    monkeypatch.setattr(sg.time, "time", lambda: next(clock))
    drv = FakeDriver(["drawer:甲"])
    status, _ = sg.wait_after_publish(drv, timeout=60, human_timeout=30,
                                      decide=lambda t: (False, "要人判斷"))
    assert status == "blocked"


def test_auto_click_still_wins_when_allowed():
    """可以代按的那種照舊代按，不等人。"""
    drv = ClickDriver(["drawer:" + ODT_ONLY])
    status, _ = sg.wait_after_publish(drv, timeout=60, human_timeout=60,
                                      decide=lambda t: (True, "ok"))
    assert status == "closed" and drv.clicked == 1
