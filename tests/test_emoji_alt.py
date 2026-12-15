"""表情符號補替代說明（校網無障礙檢查 1.1.1-K）。

2026-12-01 校網發布前多了無障礙檢查:文字裡的表情符號沒有替代說明就擋下來，
整批公告貼不出去。實測（直接打校網的檢查 API）:
    <span title="對象">🎯</span>         → 過
    <span role="img" aria-label=…>🎯</span> → 擋
    <span aria-hidden="true">🎯</span>   → 擋
    同一則漏包一個                        → 擋
所以每一個表情符號都要包 title，一個都不能漏。
"""
import re

import emoji_alt as ea

DEFAULT = "項目"


def _bare(html):
    """拿掉已包好的那些，剩下的表情符號就是漏網之魚。"""
    no_wrapped = re.sub(r'<span title="[^"]+">.*?</span>', "", html)
    no_tags = re.sub(r"<[^>]+>", "", no_wrapped)
    return ea.find_emoji(no_tags)


# ── 認得哪些算表情符號 ─────────────────────────────────────────────────────

def test_finds_common_announcement_emoji():
    for e in ["📝", "🎯", "📅", "📍", "🔗", "📎", "💰", "🌱", "📚", "🏫", "👥"]:
        assert ea.find_emoji(f"甲{e}乙") == [e], e


def test_variation_selector_kept_with_its_emoji():
    """⚠️ ☎️ 後面藏了一個看不見的 FE0F，要整組包起來，不能拆成兩半。"""
    assert ea.find_emoji("⚠️【注意事項】") == ["⚠️"]
    assert ea.find_emoji("☎️ 聯絡") == ["☎️"]


def test_compound_emoji_are_one_unit():
    assert ea.find_emoji("家庭👨‍👩‍👧") == ["👨‍👩‍👧"]
    assert ea.find_emoji("🇹🇼") == ["🇹🇼"]
    assert ea.find_emoji("👍🏻好") == ["👍🏻"]
    assert ea.find_emoji("1️⃣ 第一") == ["1️⃣"]


def test_plain_symbols_are_not_emoji():
    """→ ★ ■ ※ ① 這些是文字符號，包了反而讓讀屏念出「項目」。"""
    for s in ["→", "★", "■", "※", "①", "【", "】", "‧", "、", "1", "#", "©"]:
        assert ea.find_emoji(f"甲{s}乙") == [], s


# ── 包起來 ─────────────────────────────────────────────────────────────────

def test_heading_emoji_takes_heading_name():
    """校網版型把 🎯【對象】 畫成 <h3>🎯 對象</h3>。讀屏念「對象」最自然。"""
    out = ea.add_titles('<h3 style="x">🎯 對象</h3>', DEFAULT)
    assert out == '<h3 style="x"><span title="對象">🎯</span> 對象</h3>'


def test_bracket_heading_in_plain_paragraph():
    """排版失敗時退回的純段落版:🎯【對象】 還在同一行。"""
    out = ea.add_titles("<p>⚠️【注意事項】</p>", DEFAULT)
    assert out == '<p><span title="注意事項">⚠️</span>【注意事項】</p>'


def test_bullet_emoji_get_default_title():
    out = ea.add_titles("<p>📅活動期程：1月15日</p>", DEFAULT)
    assert out == f'<p><span title="{DEFAULT}">📅</span>活動期程：1月15日</p>'


def test_every_emoji_wrapped_none_left():
    """一則漏一個就整則被擋，所以這條最重要。"""
    html = ('<h3>📝 公告內容</h3><p>臺北市辦理。</p>'
            '<h3>📅 時間</h3><p>📅活動期程</p><p>🌱其他 ⚠️ 中間 ✨ 尾巴🎉</p>'
            '<li>👨‍👩‍👧 🇹🇼 1️⃣</li>')
    out = ea.add_titles(html, DEFAULT)
    assert _bare(out) == []
    assert out.count("<span title=") == 10


def test_attributes_and_tags_untouched():
    html = '<p style="font-family:\'Noto\'" data-x="🎯">a</p>'
    assert ea.add_titles(html, DEFAULT) == html


def test_title_is_escaped():
    out = ea.add_titles('<h3>🎯 "A"&<B></h3>'.replace("<B>", "&lt;B&gt;"), DEFAULT)
    assert 'title="&quot;A&quot;&amp;&lt;B&gt;"' in out


def test_idempotent():
    once = ea.add_titles("<h3>🎯 對象</h3><p>📅甲</p>", DEFAULT)
    assert ea.add_titles(once, DEFAULT) == once


def test_no_emoji_no_change():
    html = "<p>臺北市 → 松山 ★ 第①場</p>"
    assert ea.add_titles(html, DEFAULT) == html


# ── 預設念法放規格檔 ──────────────────────────────────────────────────────

def test_default_title_read_from_spec(tmp_path):
    p = tmp_path / "spec.md"
    p.write_text("前面\n- 條列用的表情符號，讀屏念成「重點」\n後面", encoding="utf-8")
    assert ea.default_title(str(p)) == "重點"


def test_default_title_falls_back_when_line_missing(tmp_path):
    p = tmp_path / "spec.md"
    p.write_text("沒有那一行", encoding="utf-8")
    assert ea.default_title(str(p)) == "項目"


def test_real_spec_has_the_line():
    """規格檔真的有寫 —— 不然承辦人改不到，只是剛好用到預設值。"""
    import announce_doc as ad
    text = open(ad.SPEC_MD, encoding="utf-8").read()
    assert ea.DEFAULT_TITLE_RE.search(text)


# ── 接到貼校網的那條路 ────────────────────────────────────────────────────

def test_posting_path_wraps_every_emoji():
    """走真正貼出去的那支排版（含小標換樣式），最後的 HTML 一個都不能漏。"""
    import post_web_batch as pwb
    from document_closure import document_closure_post_web as pw
    body = ("📝【公告內容】\n臺北市辦理FRC。\n\n🎯【對象】\n教師及學生。\n\n"
            "📅【時間】\n📅活動期程：116年1月15日\n\n⚠️【注意事項】\n一、甲。\n二、乙。")
    with pwb.sssh_heading_style(), pwb.accessible_html():
        out = pw._body_to_html(body, "【活動】測試")
    assert _bare(out) == []
    assert '<span title="對象">🎯</span>' in out
    assert '<span title="注意事項">⚠️</span>' in out


def test_patch_is_undone_after_use():
    import post_web_batch as pwb
    from document_closure import document_closure_post_web as pw
    real = pw._body_to_html
    with pwb.accessible_html():
        assert pw._body_to_html is not real
    assert pw._body_to_html is real


def test_custom_notice_preview_matches_posting():
    """自訂公告的預覽要跟貼出去走同一條路，所以預覽裡也要看到包好的。"""
    import custom_notice as cn
    out = cn.preview_html("【公告】測試", "📝【公告內容】\n甲 🎉。")
    assert _bare(out) == []
    assert "🎉</span>" in out
