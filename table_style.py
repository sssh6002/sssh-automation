# -*- coding: utf-8 -*-
"""
table_style.py
把公告文案排成「一覽表」版型：說明段落在上，其餘區塊排成兩欄表格。

跟老師們用的 Gem（`Gem指令_校網公告無障礙.md` 的預設版型）同一套樣式，
自動貼的公告和老師用 Gem 做的看起來才會一樣。2026-12-09 承辦人看過對照後選定。

輸入沿用 `announce_doc.md` 的格式（`emoji【區塊名】` 開新區塊），切區塊借用
`document_closure/sssh_style.py` 的 `_split_blocks`、`_linkify`（只讀不改，那是系管師的檔）。

    📝【公告內容】           → 表格前的 <p> 段落
    其他 emoji【區塊】        → 表格的一列：左欄區塊名（不帶表情符號）、右欄內容
    右欄多行                 → 帶編號（一、1.）的逐行，其餘用 <ul><li>

表格裡**不放表情符號**（承辦人：表格加表情符號太滿）：區塊名和項目符號的 emoji 都拿掉，
內文中間的 emoji 留著，交給 `emoji_alt` 補 title。
標題不重複輸出 —— 校網布告欄本身有標題列。
"""

import html
import re

from document_closure import sssh_style as _s
import emoji_alt

GREEN = "#2d5a1f"      # 對白 8.1:1、對淡綠 7.33:1，都過 AAA 7:1
ROW_BG = "#eef6ea"
CAPTION_BG = "#f4f4f4"
BORDER = "#cfe0c6"
TEXT = "#1a1a1a"
FONT = "font-family:'Microsoft JhengHei','Noto Sans TC',sans-serif;"
CAPTION = ""   # 表名列。老師回饋多餘，預設不放；要放就填字
INTRO_HEADS = ("公告內容",)

_CELL = "padding:12px 16px;border:1px solid {b};vertical-align:top;text-align:left;".format(b=BORDER)
_S = {
    "section": f"{FONT}color:{TEXT};line-height:1.9;",
    "p": f"color:{TEXT};margin:0 0 14px 0;line-height:1.9;text-align:left;",
    "wrap": "overflow-x:auto;",
    "table": (f"width:100%;border-collapse:collapse;margin:0 0 16px 0;"
              f"border:1px solid {BORDER};line-height:1.9;"),
    "caption": (f"caption-side:top;text-align:left;font-weight:700;color:{GREEN};"
                f"background:{CAPTION_BG};padding:12px 16px;"),
    "th_col": f"background:{GREEN};color:#ffffff;font-weight:700;{_CELL}",
    "th_row": f"background:{ROW_BG};color:{GREEN};font-weight:700;{_CELL}width:22%;",
    "td": f"background:#ffffff;color:{TEXT};{_CELL}",
    "ul": "margin:0;padding-left:1.4em;",
    "li": "margin:0 0 4px 0;",
    "line": "margin:0 0 4px 0;",
}
_NUMBERED_RE = re.compile(r"^(?:\d+[.、)]|[一二三四五六七八九十]+[、.]|[（(][一二三四五六七八九十\d]+[）)])")


def _strip_emoji(text):
    """拿掉表情符號（含後面的空白）。只用在區塊名與行首項目符號。"""
    return re.sub(r"\s+", " ", emoji_alt.EMOJI_RE.sub(" ", text)).strip()


def _strip_bullet(line):
    """行首當項目符號的表情符號拿掉；內文中間的不動。"""
    out = line.lstrip()
    while True:
        m = emoji_alt.EMOJI_RE.match(out)
        if not m:
            return out
        out = out[m.end():].lstrip()


def _link(line):
    # 連結顏色跟表格的綠一致（sssh_style 預設是它自己的主題色）
    return _s._linkify(line).replace(f"color:{_s.THEME};", f"color:{GREEN};")


def _cell(lines):
    lines = [_strip_bullet(l) for l in lines]
    lines = [l for l in lines if l]
    if len(lines) == 1:
        return _link(lines[0])
    if all(_NUMBERED_RE.match(l) for l in lines):
        return "".join(f'<div style="{_S["line"]}">{_link(l)}</div>' for l in lines)
    items = "".join(f'<li style="{_S["li"]}">{_link(l)}</li>' for l in lines)
    return f'<ul style="{_S["ul"]}">{items}</ul>'


def render(body, caption=CAPTION):
    """公告本文 → 一覽表 HTML fragment（<section> 起頭，全部 inline style）。"""
    intro, rows = [], []
    for head, lines in _s._split_blocks(body or ""):
        name = _strip_emoji(head) if head else ""
        if not name or name in INTRO_HEADS:
            intro += lines
        elif any(_strip_bullet(l) for l in lines):
            rows.append((name, lines))

    out = [f'<section style="{_S["section"]}">']
    out += [f'<p style="{_S["p"]}">{_link(l)}</p>' for l in intro]
    if rows:
        out.append(f'<div style="{_S["wrap"]}"><table style="{_S["table"]}">')
        if caption:  # 預設不放：老師回饋表格頂端那條資訊欄多餘（2026-12-15）
            out.append(f'<caption style="{_S["caption"]}">{html.escape(caption)}</caption>')
        out.append(f'<thead><tr><th scope="col" style="{_S["th_col"]}">項目</th>'
                   f'<th scope="col" style="{_S["th_col"]}">內容說明</th></tr></thead><tbody>')
        for name, lines in rows:
            out.append(f'<tr><th scope="row" style="{_S["th_row"]}">{html.escape(name)}</th>'
                       f'<td style="{_S["td"]}">{_cell(lines)}</td></tr>')
        out.append("</tbody></table></div>")
    out.append("</section>")
    return "".join(out)
