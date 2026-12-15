# -*- coding: utf-8 -*-
import table_style as ts

BODY = """📝【公告內容】
靜宜大學資訊學院辦理程式競賽，歡迎組隊參加。

🎯【對象】
🌱 全國高中職學生，每隊 3 人。

📅【時間】
🌱 報名截止日：2027 年 1 月 10 日
🌱 排名賽：2027 年 2 月 1 日

⚠️【注意事項】
一、報名後不得更換隊員。
二、請自備筆電。

💰【費用】
"""


def test_intro_paragraph_before_table():
    out = ts.render(BODY)
    assert out.index("靜宜大學資訊學院") < out.index("<table")
    assert "公告內容" not in out


def test_each_block_is_a_row_without_emoji():
    out = ts.render(BODY)
    assert '<th scope="row"' in out
    for name in ("對象", "時間", "注意事項"):
        assert f">{name}</th>" in out
    for e in ("🎯", "📅", "⚠️", "🌱", "📝"):
        assert e not in out


def test_empty_block_has_no_row():
    assert ">費用</th>" not in ts.render(BODY)


def test_multiline_cell_list_or_numbered():
    out = ts.render(BODY)
    assert "<li" in out and "報名截止日" in out
    assert "<div" in out and "一、報名後不得更換隊員。" in out


def test_header_and_caption_accessible():
    out = ts.render(BODY)
    assert out.count('<th scope="col"') == 2
    assert "<caption" not in out          # 老師回饋：表名列多餘，預設不放
    assert "<caption" in ts.render(BODY, caption="一覽表")
    assert "overflow-x:auto" in out


def test_no_block_means_no_table():
    out = ts.render("只有一段話。")
    assert "<table" not in out and "只有一段話。" in out


def test_inline_emoji_kept_and_links_green():
    out = ts.render("🔗【報名方式】\n報名表 🎉：https://forms.gle/abc")
    assert "🎉" in out
    assert "color:#2d5a1f" in out and "color:#0a5c44" not in out


def test_no_style_block_or_class():
    out = ts.render(BODY)
    assert "<style" not in out and "class=" not in out
