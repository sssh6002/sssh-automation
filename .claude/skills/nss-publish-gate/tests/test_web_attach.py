"""校網附件:fork 這邊自己上傳，名稱用公文寫的（校網無障礙檢查 2.4.4）。

2026-12-01 兩件事一起修:
  1. 附件名稱直接用 `29983120_11531179692_ATTCH1.pdf` → 校網檢查擋下（看不出是什麼）。
     承辦人選:用公文「附件：」那行寫的名稱，拆不準就退回「活動名 附件N」。
  2. 原本那支上傳後會刪「file 欄是空的」那幾列 —— 但校網一次收多檔時，第 2 個
     以後那幾列的 file 欄**本來就是空的**（檔案存在站台自己的狀態裡），於是只剩
     第一個附件。實測:上傳 2 個 → 剩 1 個；校網上「無人機寒假營隊」也只有 1 個。
"""
import os

import pytest

import web_attach as wa

TITLE = "【活動】116年度臺北市FRC機器人模擬場地體驗活動"


def _doc(tmp_path, line, files):
    d = tmp_path / "MWAA1"
    d.mkdir()
    (d / "29983120_11531179692內容.txt").write_text(
        f"主旨：甲\n說明：\n一、乙。\n{line}\n", encoding="utf-8")
    paths = []
    for f in files:
        (d / f).write_bytes(b"x")
        paths.append(str(d / f))
    return str(d), paths


# ── 從公文「附件：」那行取名 ──────────────────────────────────────────────

@pytest.mark.parametrize("line,want", [
    ("附件：實施計畫1份 (46075903_11531179692_1_ATTACH1.pdf)", "實施計畫"),
    ("附件：實施計畫１份 (20929788_1153013437_1_ATTACH1.pdf)", "實施計畫"),
    ("附件：116年度臺北市高級中等以下學校無人機教育領航實施計畫1份",
     "116年度臺北市高級中等以下學校無人機教育領航實施計畫"),
    ("附件：競賽重要時程表 (競賽重要時程表_1_27141859717.pdf)", "競賽重要時程表"),
    ("附件：2026三好AI創新應用競賽須知.pdf (115120001187_1_三好AI創新應用競賽須知.pdf)",
     "2026三好AI創新應用競賽須知"),
    ("附件：臺北市AI無人機教育論壇實施計畫（調整版）1份",
     "臺北市AI無人機教育論壇實施計畫（調整版）"),
    ("附件：【簡章】AI機器人開發實務研習營 (A095M0000Q_1150500303_doc1_Attach1.pdf)",
     "【簡章】AI機器人開發實務研習營"),
])
def test_name_from_attachment_line(line, want):
    assert wa.doc_name(line) == want


@pytest.mark.parametrize("line", [
    "附件：如主旨 (A09670000Q_1150019272_doc1_Attach1.pdf)",
    "附件：如文 (A09610000Q115280027700O-1.pdf)",
    "附件：如文. (x-1.pdf)",
    "附件：如說明 (1151202916_1_ATTCH1.pdf)",
    "附件：如說明四 (A095K0000Q115320043300-1.pdf)",
    "附件：(1000009A00_ATTCH1.pdf)",
    "",
])
def test_useless_line_gives_nothing(line):
    assert wa.doc_name(line) is None


@pytest.mark.parametrize("line,want", [
    ("附件：如說明 (1150000742_示範賽與觀摩交流報名.png)", "示範賽與觀摩交流報名"),
    ("附件：(0019706_AI模型訓練資料培訓工作坊_活動海報.pdf)", "AI模型訓練資料培訓工作坊_活動海報"),
    ("附件：如文 (A09610000Q115280027700O-1.pdf)", None),
    ("附件：(1000009A00_ATTCH1.pdf)", None),
])
def test_name_from_original_filename_in_parentheses(line, want):
    assert wa.paren_name(line) == want


# ── 每個檔的顯示名稱 ──────────────────────────────────────────────────────

def test_single_file_uses_document_name(tmp_path):
    d, files = _doc(tmp_path, "附件：實施計畫1份 (46075903_11531179692_1_ATTACH1.pdf)",
                    ["29983120_11531179692_ATTCH1.pdf"])
    assert wa.display_names(d, files, TITLE) == {
        "29983120_11531179692_ATTCH1.pdf": "實施計畫（PDF）"}


def test_format_follows_extension(tmp_path):
    d, files = _doc(tmp_path, "附件：無人機教育領航實施計畫1份",
                    ["29984560_1153119467_ATTCH1.odt"])
    assert wa.display_names(d, files, TITLE)[
        "29984560_1153119467_ATTCH1.odt"] == "無人機教育領航實施計畫（ODT）"


def test_useless_line_falls_back_to_activity_name(tmp_path):
    d, files = _doc(tmp_path, "附件：如主旨 (A0_1_Attach1.pdf)", ["1_2_ATTCH1.pdf"])
    assert wa.display_names(d, files, TITLE) == {
        "1_2_ATTCH1.pdf": "116年度臺北市FRC機器人模擬場地體驗活動 附件（PDF）"}


def test_multiple_files_fall_back_numbered(tmp_path):
    """「公告、時間及範圍各1份」對 3 個檔 —— 哪個名字配哪個檔拆不準（公文裡的順序
    常跟檔案順序不同），寧可用「活動名 附件N」，也不要把海報標成計畫。"""
    d, files = _doc(tmp_path, "附件：禁止遙控無人機飛航活動公告、時間及範圍各1份(a.pdf、b.pdf、c.pdf)",
                    ["9_9_ATTCH1.pdf", "9_9_ATTCH2.pdf", "9_9_ATTCH3.png"])
    got = wa.display_names(d, files, "【公告】禁止遙控無人機飛航")
    assert got == {"9_9_ATTCH1.pdf": "禁止遙控無人機飛航 附件1（PDF）",
                   "9_9_ATTCH2.pdf": "禁止遙控無人機飛航 附件2（PDF）",
                   "9_9_ATTCH3.png": "禁止遙控無人機飛航 附件3（PNG）"}


def test_file_renamed_by_hand_keeps_its_name(tmp_path):
    """承辦人自己改過名的檔（不含 ATTCH）—— 他取的名字就是要給人看的。"""
    d, files = _doc(tmp_path, "附件：如主旨", ["研習議程.pdf", "1_2_ATTCH2.pdf"])
    got = wa.display_names(d, files, TITLE)
    assert got["研習議程.pdf"] == "研習議程（PDF）"
    assert got["1_2_ATTCH2.pdf"] == "116年度臺北市FRC機器人模擬場地體驗活動 附件2（PDF）"


def test_no_content_file_still_works(tmp_path):
    d = tmp_path / "x"
    d.mkdir()
    (d / "1_2_ATTCH1.pdf").write_bytes(b"x")
    got = wa.display_names(str(d), [str(d / "1_2_ATTCH1.pdf")], TITLE)
    assert got["1_2_ATTCH1.pdf"].endswith("附件（PDF）")


def test_names_never_look_like_raw_filenames(tmp_path):
    d, files = _doc(tmp_path, "附件：如文", ["1_2_ATTCH1.pdf", "1_2_ATTCH2.jpg"])
    for name in wa.display_names(d, files, TITLE).values():
        assert "ATTCH" not in name and ".pdf" not in name.lower()


# ── 接到貼校網那條路:原本那支不碰附件，改由這邊在「發布」前自己上傳 ──────

class FakeUploader:
    def __init__(self):
        self.calls = []

    def __call__(self, driver, files, names):
        self.calls.append((driver, list(files), dict(names)))


def test_original_gets_no_attachments_and_hook_uploads(tmp_path, monkeypatch):
    import nss_publish_fixes as pwb
    from document_closure import document_closure_post_web as pw
    d, files = _doc(tmp_path, "附件：實施計畫1份", ["1_2_ATTCH1.pdf", "1_2_ATTCH2.pdf"])
    seen = {}

    def fake_submit(driver, title, body, attachments=None, sync_categories=None,
                    publish_unit=None):
        seen["attachments"] = attachments
        pw._read_board_name(driver)          # 原本那支在按「發布」前會呼叫它
        return {"selected_cats": [], "board_name": "圖書館公告"}

    monkeypatch.setattr(pw, "_submit_announcement", fake_submit)
    monkeypatch.setattr(pw, "_read_board_name", lambda driver, default="x": "圖書館公告")
    up = FakeUploader()
    monkeypatch.setattr(wa, "upload", up)

    with pwb.own_attachments():
        pw._submit_announcement("DRV", TITLE, "body", files, ["處室公告"], "圖書館")
    assert seen["attachments"] is None
    assert len(up.calls) == 1
    drv, got_files, names = up.calls[0]
    assert drv == "DRV" and got_files == files
    assert names["1_2_ATTCH1.pdf"].endswith("附件1（PDF）")


def test_no_attachments_no_upload(monkeypatch):
    import nss_publish_fixes as pwb
    from document_closure import document_closure_post_web as pw

    def fake_submit(driver, title, body, attachments=None, **kw):
        pw._read_board_name(driver)
        return True

    monkeypatch.setattr(pw, "_submit_announcement", fake_submit)
    monkeypatch.setattr(pw, "_read_board_name", lambda driver, default="x": "板")
    up = FakeUploader()
    monkeypatch.setattr(wa, "upload", up)
    with pwb.own_attachments():
        pw._submit_announcement("DRV", TITLE, "body", [])
    assert up.calls == []


def test_upload_failure_propagates_so_nothing_is_published(monkeypatch):
    """上傳或命名對不上就丟例外 —— 原本那支會接住、印 STOP、**不按發布**。"""
    import nss_publish_fixes as pwb
    from document_closure import document_closure_post_web as pw
    published = []

    def fake_submit(driver, title, body, attachments=None, **kw):
        try:
            pw._read_board_name(driver)
            published.append(True)
            return True
        except Exception:
            return False

    def boom(driver, files, names):
        raise RuntimeError("附件對不上")

    monkeypatch.setattr(pw, "_submit_announcement", fake_submit)
    monkeypatch.setattr(pw, "_read_board_name", lambda driver, default="x": "板")
    monkeypatch.setattr(wa, "upload", boom)
    with pwb.own_attachments():
        ok = pw._submit_announcement("DRV", TITLE, "body", ["/a/1_2_ATTCH1.pdf"])
    assert ok is False and published == []


def test_patches_undone(monkeypatch):
    import nss_publish_fixes as pwb
    from document_closure import document_closure_post_web as pw
    real_s, real_b = pw._submit_announcement, pw._read_board_name
    with pwb.own_attachments():
        assert pw._submit_announcement is not real_s
    assert pw._submit_announcement is real_s and pw._read_board_name is real_b


# ── 上傳後的驗證（假 driver）─────────────────────────────────────────────

class FakeDriver:
    """模擬校網表單（照 2026-12-01 實測的行為）:
    按「附件」→「新增檔案」長出一列空白；放檔進去後那列記下原始檔名，
    名稱預設等於檔名。`same_id=True` 模擬「同一毫秒長出兩列、id 重複」。"""

    def __init__(self, lose=None, same_id=False, no_state=False):
        self.rows = []                  # [{id, ori_name, name}]
        self.lose = lose or set()       # 這些檔放了也沒上去
        self.same_id = same_id
        self.no_state = no_state
        self.next_id = 100
        self.removed = 0

    def find_element(self, by, sel):
        drv = self
        rid = sel.split("_", 1)[1]

        class Inp:
            def send_keys(self, path):
                base = os.path.basename(path)
                if base in drv.lose:
                    return
                for r in drv.rows:
                    if r["id"] == rid and not r["ori_name"]:
                        r["ori_name"] = r["name"] = base
                        return
        return Inp()

    def execute_script(self, js, *args):
        if "EMPTY_ROW" in js:
            if self.no_state:
                return None
            return next((r["id"] for r in self.rows if not r["ori_name"]), None)
        if args and args[0] == "新增檔案":
            if not self.same_id:
                self.next_id += 1
            self.rows.append({"id": str(self.next_id), "ori_name": "", "name": ""})
            return True
        if "READ_ROWS" in js:
            if self.no_state:
                return None
            return [{"id": r["id"], "label": r["ori_name"], "name": r["name"]}
                    for r in self.rows]
        if "SET_NAMES" in js:
            for r in self.rows:
                if r["ori_name"] in args[0]:
                    r["name"] = args[0][r["ori_name"]]
            return True
        if "REMOVE_EMPTY" in js:
            before = len(self.rows)
            self.rows = [r for r in self.rows if r["ori_name"]]
            return before - len(self.rows)
        return None


NAMES = {"1_ATTCH1.pdf": "實施計畫（PDF）", "1_ATTCH2.pdf": "時程表（PDF）",
         "1_ATTCH3.png": "海報（PNG）"}
FILES = ["/d/1_ATTCH1.pdf", "/d/1_ATTCH2.pdf", "/d/1_ATTCH3.png"]


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(wa.time, "sleep", lambda s: None)


def test_upload_keeps_all_and_names_each():
    """多個附件全部留著（原本那支只留第一個），每個名字都對到自己的檔。"""
    drv = FakeDriver()
    wa.upload(drv, FILES, NAMES)
    assert {r["ori_name"]: r["name"] for r in drv.rows} == NAMES
    assert len({r["id"] for r in drv.rows}) == 3


def test_upload_missing_file_raises():
    drv = FakeDriver(lose={"1_ATTCH2.pdf"})
    with pytest.raises(RuntimeError, match="1_ATTCH2.pdf"):
        wa.upload(drv, FILES, NAMES, wait=0)


def test_duplicate_row_ids_raise():
    """同一毫秒長出的兩列 id 一樣 —— 名稱可能對錯列，寧可不發。"""
    drv = FakeDriver(same_id=True)
    with pytest.raises(RuntimeError):
        wa.upload(drv, FILES, NAMES, wait=0)


def test_site_changed_raises():
    drv = FakeDriver(no_state=True)
    with pytest.raises(RuntimeError, match="附件"):
        wa.upload(drv, FILES, NAMES, wait=0)
