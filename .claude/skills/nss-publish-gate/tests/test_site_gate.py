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


# ── 個資誤判規則（web_gate.yaml 的「個資誤判規則」）───────────────────────
#
# 2026-12-01 智慧小車那則的面板原文。三樣全是誤判:
#   樂益文      ← 協辦單位「樂益文創股份有限公司」被切成人名
#   2016年…    ← 報名資格「隊員出生年為 2016 年至 2021 年」
#   gmail      ← 「聯絡方式：…籌備團隊 nuac1010@gmail.com」

CAR_PANEL = """無障礙
◀
2
個資審查
▶
存檔前建議先修正
圖書館公告
無障礙 沒問題　·　個資審查 2 個
附件與連結
1
1
附件與連結
個資審查
中風險
附件的檔案內容疑似有個資：
・姓名（很可能）：樂益文
・出生日期（可能）：2016年、2021年、2009年、2015年
・Email（很可能）：nuac1010@gmail.com
可能識別特定個人：這次上稿的內容裡同時有姓名和個人信箱、姓名和出生日期。
怎麼改
打開這個附件檢查
2027 START! AI智慧小車全國競賽實施計畫（PDF）
編輯器內容
1
2
內容
個資審查
中風險
這裡疑似有Email（很可能）：nuac1010@gmail.com
可能識別特定個人：這次上稿的內容裡同時有姓名和個人信箱。
nuac1010@gmail.com
重新檢查
先不存檔
仍要存檔"""

CAR_ATTACH = ("三、協辦單位：財團法人恒大文教基金會、智高實業股份有限公司、樂益文創股份有限公司、"
              "鴻海教育基金會\n"
              "② A 組（國小組）：隊員出生年為 2016 年至 2021 年（含）。\n"
              "③ B 組（國高中組）：隊員出生年為 2009 年至 2015 年（含）。\n"
              "十六、聯絡方式：第八屆 2027 START! AI 智慧小車全國競賽籌備團隊 nuac1010@gmail.com\n")
CAR_BODY = "☎️【聯絡方式】\n國立臺灣師範大學林小姐 02-7734-3440\n賽事籌備團隊信箱：nuac1010@gmail.com"


def _txt(tmp_path, text, name="a.txt"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_parse_findings_from_real_panel():
    cards = sg.parse_cards(CAR_PANEL)
    assert len(cards) == 2
    kinds = [(f.kind, f.values) for c in cards for f in c.findings]
    assert ("姓名", ["樂益文"]) in kinds
    assert ("出生日期", ["2016年", "2021年", "2009年", "2015年"]) in kinds
    assert ("Email", ["nuac1010@gmail.com"]) in kinds


def test_car_case_all_false_positives_is_overridable(tmp_path):
    f = _txt(tmp_path, CAR_ATTACH)
    ok, why = sg.overridable(CAR_PANEL, sg.load_rules(), [f], body=CAR_BODY)
    assert ok, why
    assert "樂益文" in why and "出生" in why


def test_real_person_name_is_not_cleared(tmp_path):
    """真的人名後面接學校（中間有空白或標點）不算「公司名被切開」。"""
    panel = CAR_PANEL.replace("樂益文", "王小明")
    f = _txt(tmp_path, CAR_ATTACH + "承辦人：王小明 南門國中老師\n")
    ok, why = sg.overridable(panel, sg.load_rules(), [f], body=CAR_BODY)
    assert not ok and "王小明" in why


def test_every_occurrence_must_be_explained(tmp_path):
    """同一個字在別處以真個資的樣子出現 → 不放行。"""
    f = _txt(tmp_path, CAR_ATTACH + "家長聯絡人：樂益文\n")
    ok, why = sg.overridable(CAR_PANEL, sg.load_rules(), [f], body=CAR_BODY)
    assert not ok and "樂益文" in why


def test_real_birthday_not_cleared(tmp_path):
    panel = CAR_PANEL.replace("2016年、2021年、2009年、2015年", "2009年")
    f = _txt(tmp_path, CAR_ATTACH.replace("隊員出生年為 2009 年至 2015 年", "得獎者生於 2009 年")
             .replace("隊員出生年為 2016 年至 2021 年", "甲"))
    ok, _ = sg.overridable(panel, sg.load_rules(), [f], body=CAR_BODY)
    assert not ok


def test_personal_email_without_organizer_context_not_cleared(tmp_path):
    panel = CAR_PANEL
    att = CAR_ATTACH.replace("十六、聯絡方式：第八屆 2027 START! AI 智慧小車全國競賽籌備團隊", "家長王先生")
    body = "有問題請寫信 nuac1010@gmail.com"
    ok, why = sg.overridable(panel, sg.load_rules(), [_txt(tmp_path, att)], body=body)
    assert not ok and "nuac1010" in why


def test_value_not_found_anywhere_not_cleared(tmp_path):
    """面板說有、原文找不到 → 沒辦法確認，不放行。"""
    f = _txt(tmp_path, "什麼都沒有")
    assert not sg.overridable(CAR_PANEL, sg.load_rules(), [f], body="")[0]


def test_never_types_block_even_if_rule_would_match(tmp_path):
    panel = CAR_PANEL.replace("・Email（很可能）：nuac1010@gmail.com",
                              "・手機號碼（很可能）：0912-345-678")
    f = _txt(tmp_path, CAR_ATTACH + "籌備團隊 0912-345-678\n")
    ok, why = sg.overridable(panel, sg.load_rules(), [f], body=CAR_BODY)
    assert not ok and "手機號碼" in why


def test_unknown_type_not_cleared(tmp_path):
    panel = CAR_PANEL.replace("・Email（很可能）", "・病歷號碼（很可能）")
    f = _txt(tmp_path, CAR_ATTACH)
    assert not sg.overridable(panel, sg.load_rules(), [f], body=CAR_BODY)[0]


def test_card_count_mismatch_not_cleared(tmp_path):
    """面板說 3 個、只解析出 2 張卡 → 有沒看懂的那張，不放行。"""
    panel = CAR_PANEL.replace("個資審查 2 個", "個資審查 3 個")
    f = _txt(tmp_path, CAR_ATTACH)
    assert not sg.overridable(panel, sg.load_rules(), [f], body=CAR_BODY)[0]


def test_local_scan_still_blocks_mobile_in_pdf_text(tmp_path):
    """規則都過了，但本機掃附件看到手機號碼 → 不放行。"""
    f = _txt(tmp_path, CAR_ATTACH + "緊急聯絡 0912-345-678\n")
    ok, why = sg.overridable(CAR_PANEL, sg.load_rules(), [f], body=CAR_BODY)
    assert not ok and "手機" in why


def test_rules_absent_means_no_false_positive_clearing(tmp_path):
    f = _txt(tmp_path, CAR_ATTACH)
    rules = {"讀不懂內容可代按的附件格式": ["odt"]}
    assert not sg.overridable(CAR_PANEL, rules, [f], body=CAR_BODY)[0]


def test_odt_case_still_works_with_new_parser(tmp_path):
    f = _odt(tmp_path, "聯絡信箱 xxxx@xxxx.tp.edu.tw")
    assert sg.overridable(ODT_ONLY, RULES, [f])[0]


def test_birth_year_range_with_birth_after(tmp_path):
    """「為 2016 年至 2021 年（含）出生」—— 出生在年份後面（智慧小車附件第二處的寫法）。"""
    att = CAR_ATTACH + "2. 聯盟組依出生年認定參賽組別：A 組（國小組）為2016 年至2021 年（含）出生；\n"
    ok, why = sg.overridable(CAR_PANEL, sg.load_rules(), [_txt(tmp_path, att)], body=CAR_BODY)
    assert ok, why


def test_lone_birth_year_after_name_not_cleared(tmp_path):
    panel = CAR_PANEL.replace("2016年、2021年、2009年、2015年", "2009年")
    att = CAR_ATTACH.replace("隊員出生年為 2009 年至 2015 年", "王小明 2009 年出生")
    att = att.replace("隊員出生年為 2016 年至 2021 年", "甲")
    assert not sg.overridable(panel, sg.load_rules(), [_txt(tmp_path, att)], body=CAR_BODY)[0]
