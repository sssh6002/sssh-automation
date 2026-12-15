# -*- coding: utf-8 -*-
"""post_web_batch.py（校網張貼）的把關測試。

這是整套流程裡**唯一真的對外**的動作，所以這裡釘的是四件事:

  1. 沒有在「張貼」欄打 OK 的，永遠不會被貼（承辦人逐筆勾，跟陳核頁對稱）
  2. 文案裡有「待查核」網址的一律擋下 —— 那可能是來文夾帶的指令
  3. `--go` 一定要帶 `--expect`，而且動手前自己再算一次
  4. 換掉 `_parse_summary` / 版型常數之後**一定要還原**
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import announce_doc as ad  # noqa: E402
import post_web_batch as pwb  # noqa: E402
import review_sheet as rs  # noqa: E402

openpyxl = pytest.importorskip("openpyxl")

TEXT = "【研習】測試公告\n\n📝【公告內容】\n一、內容甲。"


@pytest.fixture
def env(tmp_path, monkeypatch):
    """假工作區＋假審核表。絕不碰桌面那份真的「公告彙整.xlsx」。"""
    from document_closure import document_closure_post_web as pw
    work = tmp_path / "document_download"
    work.mkdir()
    sheet = str(tmp_path / "表.xlsx")
    monkeypatch.setattr(rs, "SCAN_DIRS", [str(work)])
    monkeypatch.setattr(rs, "sheet_path", lambda: sheet)
    monkeypatch.setattr(pwb, "_doc_dir",
                        lambda no: str(work / no) if (work / no).is_dir() else None)
    # 判定來源預設都「可以貼」，個別測試再覆蓋回去。
    monkeypatch.setattr(pw, "_parse_summary",
                        lambda d: {"handling": "於官網公告", "title": "主旨",
                                   "body": "1. 甲", "sync_categories": ["研習資訊"]})
    monkeypatch.setattr(pw, "_should_post", lambda s: True)
    monkeypatch.setattr(pw, "_already_announced", lambda d: False)
    import taipeion_login_selenium as tls
    monkeypatch.setattr(tls, "_read_config",
                        lambda k: "系管師群組" if k == "sssh_publish_unit" else None)
    return work, sheet


def _doc(work, no):
    d = work / no
    d.mkdir()
    return d


# ── 逐筆勾選才算數 ─────────────────────────────────────────────────────────

def test_unchecked_is_never_posted(env):
    """沒在「張貼」欄打 OK 的，永遠不會進「可貼」。

    承辦人 2026-08-11 的要求:「張貼要和陳核一樣，是我逐筆勾選，不能直接就跑」。
    """
    work, sheet = env
    for no in ("MWAA0001", "MWAA0002"):
        _doc(work, no)
    rs.upsert([{"文號": "MWAA0001", "公告": TEXT},                  # 沒勾
               {"文號": "MWAA0002", "公告": TEXT, "張貼": "OK"}],   # 勾了
              path=sheet)
    ready, blocked, cand, _ = pwb.plan(sheet)
    assert [i["文號"] for i in ready] == ["MWAA0002"]
    assert [i["文號"] for i in cand] == ["MWAA0001"]
    assert blocked == []


def test_checked_but_broken_goes_to_blocked(env):
    """勾了但貼不出去的要單獨一堆，不能默默混進可貼。"""
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "張貼": "OK"}, path=sheet)   # 公告欄空的
    ready, blocked, _, _ = pwb.plan(sheet)
    assert ready == []
    assert "公告欄是空的" in blocked[0]["擋下原因"]


# ── 待查核網址一律擋下 ─────────────────────────────────────────────────────

def test_stray_link_is_blocked_from_posting(env):
    """文案裡有「待查核」網址 → 擋下，不給貼。

    那種網址可能是 AI 幻覺，也可能是來文 PDF 裡夾帶的指令。公告頁只標紅提醒
    （那時還沒對外），到張貼這一步就是**幫它散布出去**，必須擋。
    """
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "張貼": "OK",
               "公告": TEXT + "\n\n" + ad.STRAY_MARK + "以下網址…"}, path=sheet)
    ready, blocked, _, _ = pwb.plan(sheet)
    assert ready == []
    assert "待查核" in blocked[0]["擋下原因"]


def test_already_announced_is_blocked(env, monkeypatch):
    """已經貼過的不再貼一次（重複公告在校網上很難看）。"""
    from document_closure import document_closure_post_web as pw
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    monkeypatch.setattr(pw, "_already_announced", lambda d: True)
    ready, blocked, _, _ = pwb.plan(sheet)
    assert ready == []
    assert "已經公告過" in blocked[0]["擋下原因"]


# ── 擋下來的時候要講得出「什麼時候貼的、貼到哪一板」 ───────────────────────
#
# 2026-09-15 番茄看到「已經公告過了」卻在校網首頁找不到那兩則,回頭來問。
# 實際上有貼成功 —— 他停在首頁預設的「重要消息」分頁,那兩則掛的是圖書館公告。
# 訊息講得出板名,他自己就能去對,不用回頭一筆一筆問。

MARKER = ("2026-09-14T08:48:55_已公告。\n"
          "主旨:【活動】測試\n"
          "公告於:圖書館公告。同步顯示於:硏習資訊+處室公告。\n")


def test_why_reads_marker_in_folder(env):
    """公文夾內有三行格式的 *已公告.txt → 時間與板名都印出來。"""
    work, _ = env
    d = _doc(work, "MWAA0001")
    (d / "29472131_1153097480已公告.txt").write_text(MARKER, encoding="utf-8")
    assert (pwb.already_announced_why(str(d))
            == "已經公告過了（2026-09-14 08:48 貼到 圖書館公告）")


def test_why_falls_back_to_ledger_in_another_workspace(env, monkeypatch, tmp_path):
    """結案把公文夾搬走、標記沒跟著搬 —— 清冊仍要翻得到那一列。

    張貼是在收文區做的（標記與清冊都寫在 document_download）,結案後公文夾人在
    document_download_closure。只翻公文夾自己那一層的話這裡會查不到。
    """
    work, _ = env
    closure = tmp_path / "document_download_closure"
    closure.mkdir()
    monkeypatch.setattr(rs, "SCAN_DIRS", [str(work), str(closure)])
    (work / "_已公告清單.csv").write_text(
        "公文檔號,時間,主旨,公告於,同步顯示於\n"
        "MWAA0001,2026-09-14T08:49:17,【競賽】測試,圖書館公告,課外活動+處室公告\n",
        encoding="utf-8-sig")
    moved = closure / "MWAA0001"      # 搬過去之後夾內沒有 *已公告.txt
    moved.mkdir()
    assert (pwb.already_announced_why(str(moved))
            == "已經公告過了（2026-09-14 08:49 貼到 圖書館公告）")


def test_why_stays_vague_when_there_is_nothing_to_read(env):
    """人工丟一個空的 *已公告.txt 標「免公告」是允許的用法 —— 解不出來就別瞎掰。"""
    work, _ = env
    d = _doc(work, "MWAA0001")
    (d / "免公告已公告.txt").write_text("", encoding="utf-8")
    why = pwb.already_announced_why(str(d))
    assert why.startswith("已經公告過了（資料夾有")
    assert "2026" not in why


def test_already_announced_gate_checks_other_workspaces_too(env, monkeypatch, tmp_path):
    """公文貼過之後被存查搬到 document_download_closure，張貼頁不能再把它排回可貼。

    2026-09-23 番茄實測 `MWAA1156009438`:校網上確認已經貼出去了，張貼頁卻還在
    顯示「會貼上校網」。根因是 `_already_announced`（原作者那支）只翻公文夾
    **目前**所在工作區根目錄的清冊 —— 存查把公文夾搬到 document_download_closure、
    重新解壓成全新資料夾（標記檔消失是已知情況），但清冊那一列還留在舊的
    document_download，`plan()` 因此判定「可以貼」，有重複公告的風險。
    """
    from document_closure import document_closure_post_web as pw
    work, sheet = env
    closure = tmp_path / "document_download_closure"
    closure.mkdir()
    monkeypatch.setattr(rs, "SCAN_DIRS", [str(work), str(closure)])
    monkeypatch.setattr(pwb, "_doc_dir",
                        lambda no: str(closure / no) if (closure / no).is_dir() else None)
    (work / "_已公告清單.csv").write_text(
        "公文檔號,時間,主旨,公告於,同步顯示於\n"
        "MWAA0001,2026-09-16T13:38:12,【培訓】測試,圖書館公告,課外活動+處室公告\n",
        encoding="utf-8-sig")
    moved = closure / "MWAA0001"      # 存查重新解壓的「全新」資料夾，沒有 *已公告.txt
    moved.mkdir()
    monkeypatch.setattr(pw, "_already_announced", lambda d: False)  # 目前工作區的清冊是空的
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    ready, blocked, _, _ = pwb.plan(sheet)
    assert ready == []
    assert "已經公告過" in blocked[0]["擋下原因"]


def test_missing_publish_unit_warns(env, monkeypatch):
    """env.env 缺 sssh_publish_unit → 先警告，不要讓人按下去才在發佈那步停住。"""
    import taipeion_login_selenium as tls
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    monkeypatch.setattr(tls, "_read_config", lambda k: None)
    ready, _, _, warn = pwb.plan(sheet)
    assert warn and "sssh_publish_unit" in warn[0]
    # 警告歸警告，清單照算 —— 但 run() 會擋下來（見 test_run_stops_on_warning）。
    assert [i["文號"] for i in ready] == ["MWAA0001"]


def test_run_stops_on_warning(env, monkeypatch):
    """有警告（例如缺 sssh_publish_unit）就不要開 Chrome ——

    跑下去只會在發佈那步停住，而那時 Chrome 已經開了、校網也登入了。
    """
    import taipeion_login_selenium as tls
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    monkeypatch.setattr(tls, "_read_config", lambda k: None)
    monkeypatch.setattr(
        "post_web_review._launch_bare_chrome",
        lambda: pytest.fail("有警告就不該開 Chrome"))
    assert pwb.run(["MWAA0001"], sheet) == (0, 0)


# ── 動手前再算一次 ─────────────────────────────────────────────────────────

def test_run_refuses_when_list_changed(env, monkeypatch):
    """畫面看到的跟現在算的不一樣 → 一筆都不貼。"""
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    monkeypatch.setattr(
        "post_web_review._launch_bare_chrome",
        lambda: pytest.fail("清單對不上就不該開 Chrome"))
    assert pwb.run(["MWAA0002"], sheet) == (0, 0)


def test_run_refuses_when_content_changed(env, monkeypatch):
    """文號一樣、**文案被換掉了** → 一筆都不貼。

    2026-08-12 審出來的洞:原本只比文號。確認框開著的時候有人在 Excel 動了
    「公告」欄（或另一邊剛跑完產文案），貼出去的就不是他看過的字 ——
    而這是唯一對外的動作。
    """
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    monkeypatch.setattr(
        "post_web_review._launch_bare_chrome",
        lambda: pytest.fail("內容對不上就不該開 Chrome"))
    assert pwb.run(["MWAA0001:0000000000"], sheet) == (0, 0)


def test_fingerprint_follows_the_words(env):
    """指紋要跟著標題／內文／分類／附件動，文號變不變不影響它。"""
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    before = pwb.fingerprint(pwb.plan(sheet)[0][0])
    rs.upsert({"文號": "MWAA0001", "公告": TEXT + "（改了一句）"},
              path=sheet, overwrite=True)
    after = pwb.fingerprint(pwb.plan(sheet)[0][0])
    assert before and after and before != after
    # UI 拿到的是 _slim 的結果 —— 指紋要在裡面，不然畫面沒東西可帶回來。
    assert pwb._slim(pwb.plan(sheet)[0][0])["指紋"] == after


def test_failed_post_exits_nonzero(env, monkeypatch):
    """沒貼完一定要用非 0 結束碼離開。

    UI 判斷成敗只看結束碼(0 → 寫「張貼結束」、3 秒自動收起面板、報成功)。
    陳核與存查失敗都 SystemExit(1)，張貼原本沒有 —— 於是「一筆都沒貼」跟
    「全部貼完」在畫面上長得一模一樣，而這是唯一對外的動作。
    """
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    monkeypatch.setattr(sys, "argv",
                        ["post_web_batch.py", "--go", "--expect=MWAA0001",
                         "--path", sheet])
    monkeypatch.setattr(pwb, "run", lambda *a, **k: (0, 1))     # 一筆都沒貼成功
    with pytest.raises(SystemExit) as e:
        pwb.main()
    assert e.value.code == 1

    monkeypatch.setattr(pwb, "run", lambda *a, **k: (0, 0))     # 被關卡擋下
    with pytest.raises(SystemExit) as e:
        pwb.main()
    assert e.value.code == 1


def test_full_success_exits_zero(env, monkeypatch):
    work, sheet = env
    _doc(work, "MWAA0001")
    rs.upsert({"文號": "MWAA0001", "公告": TEXT, "張貼": "OK"}, path=sheet)
    monkeypatch.setattr(sys, "argv",
                        ["post_web_batch.py", "--go", "--expect=MWAA0001",
                         "--path", sheet])
    monkeypatch.setattr(pwb, "run", lambda *a, **k: (2, 2))
    pwb.main()                                  # 不該拋 SystemExit


def test_parse_expect_allows_bare_doc_no():
    """手動跑 CLI 時只打文號也要能用（那種就只比清單、不比內容）。"""
    assert pwb.parse_expect(["MWAA0001", "MWAA0002:abc123"]) == {
        "MWAA0001": None, "MWAA0002": "abc123"}


def test_go_requires_expect(monkeypatch, capsys):
    """`--go` 不帶 `--expect` 直接拒絕 —— 這是唯一對外的動作。"""
    monkeypatch.setattr(sys, "argv", ["post_web_batch.py", "--go"])
    with pytest.raises(SystemExit):
        pwb.main()
    assert "--expect" in capsys.readouterr().out


# ── 替換完一定要還原 ───────────────────────────────────────────────────────

def test_summary_swap_only_touches_title_and_body():
    """換 `_parse_summary` 時**只換 title/body**，其他欄位原樣保留。

    承辦文字（_should_post 要用）與同步分類（決定貼到哪些類別）都靠它們，
    一起換掉會出鬼故事。
    """
    from document_closure import document_closure_post_web as pw
    real = pw._parse_summary
    base = {"handling": "於官網公告", "title": "舊主旨", "body": "1. 舊條列",
            "category": "研習", "sync_categories": ["研習資訊"]}
    pw._parse_summary = lambda d: dict(base)
    pw._doc_no_of = lambda d: "MWAA0001"
    try:
        with pwb.announcement_as_summary({"MWAA0001": TEXT}):
            got = pw._parse_summary("任何目錄")
        assert got["title"] == "【研習】測試公告"
        assert "📝【公告內容】" in got["body"]
        assert got["handling"] == "於官網公告"           # 沒被動
        assert got["sync_categories"] == ["研習資訊"]     # 沒被動
        assert got["category"] == "研習"                 # 沒被動
    finally:
        pw._parse_summary = real


def test_summary_swap_survives_corrupt_summary():
    """原作者的貼文迴圈會讀到換過的那支 —— 壞掉的總結檔不能把整趟貼文拖垮。"""
    from document_closure import document_closure_post_web as pw
    real = pw._parse_summary

    def broken(d):
        raise UnicodeDecodeError("utf-8", b"\xbf", 0, 1, "invalid start byte")
    pw._parse_summary = broken
    try:
        with pwb.announcement_as_summary({"MWAA0001": TEXT}):
            assert pw._parse_summary("壞掉的目錄") is None
    finally:
        pw._parse_summary = real


def test_summary_swap_restores_even_on_error():
    from document_closure import document_closure_post_web as pw
    real = pw._parse_summary
    with pytest.raises(RuntimeError):
        with pwb.announcement_as_summary({}):
            raise RuntimeError("中斷")
    assert pw._parse_summary is real


def test_heading_style_applies_and_restores():
    """版型改靠左、字大一級;用完**一定要還原**。

    `sssh_style.py` 在 document_closure/ 底下（系管師那條路也在用），
    沒還原的話他跑 main.py 3 貼出去的版面會跟著變。
    """
    from document_closure import sssh_style
    old = sssh_style._S["h3"]
    with pwb.sssh_heading_style():
        cur = sssh_style._S["h3"]
        assert "text-align:left" in cur
        assert "font-size:1.3em" in cur
    assert sssh_style._S["h3"] == old


def test_heading_style_restores_even_on_error():
    from document_closure import sssh_style
    old = sssh_style._S["h3"]
    with pytest.raises(RuntimeError):
        with pwb.sssh_heading_style():
            raise RuntimeError("中斷")
    assert sssh_style._S["h3"] == old


def test_page_layout_table_applies_and_restores():
    """一覽表版型換的是 `_body_to_html`（系管師的檔），用完一定要還原。"""
    from document_closure import document_closure_post_web as pw
    real = pw._body_to_html
    with pwb.page_layout("一覽表"):
        out = pw._body_to_html("📝【公告內容】\n說明。\n\n🎯【對象】\n高中生", "標")
        assert '<th scope="row"' in out and "🎯" not in out
    assert pw._body_to_html is real


def test_page_layout_card_uses_heading_style():
    from document_closure import sssh_style
    old = sssh_style._S["h3"]
    with pwb.page_layout("卡片"):
        assert "text-align:left" in sssh_style._S["h3"]
    assert sssh_style._S["h3"] == old


def test_page_layout_falls_back_to_card_on_error(monkeypatch):
    import table_style
    from document_closure import document_closure_post_web as pw

    def boom(body):
        raise ValueError("壞")
    monkeypatch.setattr(table_style, "render", boom)
    with pwb.page_layout("一覽表"):
        out = pw._body_to_html("【對象】\n高中生", "標")
    assert "<section" in out and "高中生" in out


def test_page_layout_then_accessible_html_wraps_table():
    """順序：page_layout 在外、accessible_html 在內，無障礙修正才會包到一覽表上。"""
    from document_closure import document_closure_post_web as pw
    with pwb.page_layout("一覽表"), pwb.accessible_html():
        out = pw._body_to_html("📝【公告內容】\n說明 🎉 好玩", "標")
    assert '<span title=' in out and "🎉" in out


# ── 發布單位:設完要讀回來確認 ───────────────────────────────────────────────
#
# 2026-08-12 實跑:貼三篇，校網「單位」欄兩篇對、一篇是圖書館，而 log 上兩筆都印
# `OK:發布單位(自訂下拉)已選「資訊媒體組」`—— **那個 OK 是假的**。
# 從實物讀到:那欄是 `input[id^=ct-etAnnoGroup-]`，沒選時是「無群組」，
# 旁邊 hidden 才是真正送出去的群組 id。

UNIT = "資訊媒體組"


def _patched_selector(monkeypatch, real=lambda d, u: True, reads=(), clicks=()):
    """裝上 verified_publish_unit，回被換過的那支。

    reads  —— read_publish_unit 依序回什麼（最後一個會一直重複）
    clicks —— click_unit_option 依序回什麼（同上）
    """
    from document_closure import document_closure_post_web as pw
    monkeypatch.setattr(pw, "_select_publish_unit", real)
    seq = {"r": 0, "c": 0}

    def pick(kind, pool):
        i = seq[kind]
        seq[kind] += 1
        return pool[min(i, len(pool) - 1)] if pool else None

    monkeypatch.setattr(pwb, "read_publish_unit", lambda d: pick("r", list(reads)))
    monkeypatch.setattr(pwb, "open_unit_dropdown", lambda d: True)
    monkeypatch.setattr(pwb, "unit_option_count", lambda d, u: 2)
    monkeypatch.setattr(pwb, "click_unit_option",
                        lambda d, u, i: pick("c", list(clicks)))
    monkeypatch.setattr(pwb.time, "sleep", lambda *a: None)
    with pwb.verified_publish_unit(tries=2, wait=0):
        return pw._select_publish_unit


def _st(value):
    return {"value": value, "id": "ct-etAnnoGroup-x", "hidden": ""}


def test_unit_verified_ok(monkeypatch):
    """原本那支就設對了 → 直接放行。"""
    sel = _patched_selector(monkeypatch, reads=[_st(UNIT)])
    assert sel(object(), UNIT) is True


def test_unit_clicks_option_itself_then_verifies(monkeypatch):
    """原本那支沒設進去 → 自己點下拉的候選 → 讀回來對了才放行。"""
    sel = _patched_selector(monkeypatch,
                            reads=[_st("圖書館"), _st(UNIT)], clicks=[True])
    assert sel(object(), UNIT) is True


def test_unit_blocks_when_never_set(monkeypatch):
    """怎麼點都設不進去 → 回 False，讓 _submit_announcement 停下不發。

    沒選單位的公告會被校網掛成該頁所屬單位（圖書館）——
    **寧可不貼，也不要貼成別的單位。**
    2026-08-12 實跑就是這個結果:擋住、一筆都沒貼、結束碼 1。
    """
    sel = _patched_selector(monkeypatch, reads=[_st("圖書館")], clicks=[True])
    assert sel(object(), UNIT) is False


def test_unit_hidden_field_is_not_a_gate(monkeypatch):
    """`hidden` 只印出來參考，**不當判斷依據**。

    當初以為那是送出去的群組 id，但那是猜的（那一列附近不只一個 hidden）。
    拿沒證實的東西當閘門，結果會是「明明選對了卻整批不給貼」。
    證實過的判斷只有一個:那個 input 的值要等於要的單位。
    """
    sel = _patched_selector(monkeypatch, reads=[_st(UNIT)])
    assert sel(object(), UNIT) is True          # hidden 是空的，照樣放行


def test_unit_does_not_block_when_unreadable(monkeypatch):
    """讀不到那個欄位（站台改版換了 id）→ **不擋**，只大聲警告。

    假警告會讓真警告一起被當成裝飾（坑 #13）;而這道擋下去的代價是整批停下，
    不能靠猜。只在「證明是錯的」時候擋。
    """
    sel = _patched_selector(monkeypatch, reads=[None])
    assert sel(object(), UNIT) is True


def test_unit_wrapper_restores_even_on_error():
    from document_closure import document_closure_post_web as pw
    real = pw._select_publish_unit
    with pytest.raises(RuntimeError):
        with pwb.verified_publish_unit():
            raise RuntimeError("中斷")
    assert pw._select_publish_unit is real


# ── 文案拆解 ───────────────────────────────────────────────────────────────

def test_split_takes_first_line_as_title():
    title, body = pwb.split_announcement(TEXT)
    assert title == "【研習】測試公告"
    assert body.startswith("📝【公告內容】")
    assert "【研習】測試公告" not in body        # 標題不重複出現在內文


def test_split_handles_empty():
    assert pwb.split_announcement("") == ("", "")
    assert pwb.split_announcement(None) == ("", "")
