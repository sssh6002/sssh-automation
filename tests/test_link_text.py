"""連結文字改成說明，不顯示長網址（校網無障礙檢查 2.4.4-B）。

2026-12-01 實測校網檢查 API:連結文字是網址、長度到 36 字 → 擋（必改）;
32 字以下過。說明文字、小標名、甚至只寫網域都過。
承辦人選 A:**說明當連結**（網址藏進連結裡，畫面只看到說明）。
"""
import re

import link_text as lt

A = ('<a href="{u}" target="_blank" rel="noopener noreferrer" title="另開新視窗" '
     'style="color:#0a5c44;">{t}<span style="position:absolute;">（另開新視窗）</span></a>')
LONG = "https://forms.gle/PQStYLFRoBBcdmSA6"          # 36 字，會被擋
SHORT = "https://reurl.cc/8YK844"                       # 23 字，過


def a(u, t=None):
    return A.format(u=u, t=t if t is not None else u)


def texts(html):
    # title 可能是「另開新視窗」或「連結文字（另開新視窗）」（describe_titles 之後）
    return re.findall(r'title="[^"]*另開新視窗）?"[^>]*>(.*?)<span', html)


def test_label_line_before_becomes_link_text():
    html = f'<p style="x">線上說明會報名表單：</p><p style="y">{a(LONG)}</p>'
    out = lt.readable_links(html)
    assert texts(out) == ["線上說明會報名表單"]
    assert "線上說明會報名表單：</p>" not in out          # 說明那行併進來了，不重複
    assert f'href="{LONG}"' in out                        # 網址還在連結裡


def test_label_keeps_its_leading_emoji_outside_link():
    html = f'<p>🔗 線上報名：</p><p>{a(LONG)}</p>'
    out = lt.readable_links(html)
    assert texts(out) == ["線上報名"]
    assert out.startswith("<p>🔗 <a ")


def test_short_url_with_label_also_uses_label():
    """A 是統一的寫法:有說明就用說明，不管網址長短。"""
    out = lt.readable_links(f'<p>填寫線上表單報名：</p><p>{a(SHORT)}</p>')
    assert texts(out) == ["填寫線上表單報名"]


def test_same_line_label():
    out = lt.readable_links(f'<p>🔗 競賽辦法與報名資訊：{a("http://www.aerc1988.com.tw")}</p>')
    assert texts(out) == ["競賽辦法與報名資訊"]
    assert out.startswith("<p>🔗 <a ")


def test_url_right_under_heading_uses_heading_name():
    out = lt.readable_links(f'<h3 style="h">🔗 報名方式</h3><p>{a(LONG)}</p>')
    assert texts(out) == ["報名方式"]


def test_table_row_uses_left_cell():
    html = f'<tr><td style="t">報名網址</td><td style="t">{a(LONG)}</td></tr>'
    assert texts(lt.readable_links(html)) == ["報名網址"]


def test_no_label_long_url_shows_site_name():
    out = lt.readable_links(f'<p>名額有限，額滿為止。</p><p>🔗 {a(LONG)}</p>')
    assert texts(out) == ["forms.gle"]


def test_no_label_short_url_left_alone():
    html = f'<p>名額有限，額滿為止。</p><p>🔗 {a(SHORT)}</p>'
    assert lt.readable_links(html) == html


def test_link_with_real_text_untouched():
    html = f'<p>報名：</p><p>{a(LONG, "報名表單")}</p>'
    assert lt.readable_links(html) == html


def test_sentence_before_is_not_a_label():
    """前一行是一句話（不是冒號結尾）就不是說明，不能拿整句當連結文字。"""
    out = lt.readable_links(f'<p>研習前一日至在職研習網報名，依先後順序錄取。</p><p>{a(LONG)}</p>')
    assert texts(out) == ["forms.gle"]


def test_escaped_url_in_text_matches_href():
    u = "https://example.com/a?x=1&amp;y=2&amp;zzzzzz=3"
    out = lt.readable_links(f'<p>報名：</p><p>{a(u)}</p>')
    assert texts(out) == ["報名"]


def test_every_long_url_text_is_gone_on_real_render():
    """走真正貼出去的排版，最後不能有任何一個 >32 字的網址當連結文字。"""
    import post_web_batch as pwb
    from document_closure import document_closure_post_web as pw
    body = ("📝【公告內容】\n甲。\n\n🔗【報名方式】\n" + LONG + "\n線上說明會連結：\n"
            "https://meet.google.com/qst-cgen-hdk\n\n📎【相關資訊】\n"
            "🔗 智慧小車官網（錄取名單公告處）：\n"
            "https://sites.google.com/a/go.pymhs.tyc.edu.tw/startlearning/\n"
            "- 報名表：https://forms.gle/AAAAAAAAAAAAAAAAA\n"
            "- 簡章：https://forms.gle/BBBBBBBBBBBBBBBBB\n")
    with pwb.sssh_heading_style(), pwb.accessible_html():
        out = pw._body_to_html(body, "【活動】測試")
    for t in texts(out):
        assert not (t.startswith("http") and len(t) > 32), t
    assert "報名方式" in texts(out)
    assert "線上說明會連結" in texts(out)
    assert any(t.startswith("智慧小車官網") for t in texts(out))


# ── title 寫出連結去哪（老師回饋 2026-12-15）──────────────────────────────

def test_title_names_the_link():
    a = ('<a href="https://forms.gle/x" target="_blank" title="另開新視窗" style="c">'
         '伴侶工作坊報名表單<span style="position:absolute;">（另開新視窗）</span></a>')
    out = lt.describe_titles(a)
    assert 'title="伴侶工作坊報名表單（另開新視窗）"' in out
    assert ">伴侶工作坊報名表單<span" in out


def test_title_after_long_url_replaced():
    html = f"<p>報名表：</p><p>{a(LONG)}</p>"
    out = lt.describe_titles(lt.readable_links(html))
    assert 'title="報名表（另開新視窗）"' in out
