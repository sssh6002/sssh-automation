"""連結文字改成說明，不在畫面上顯示長網址（校網無障礙檢查 2.4.4-B）。

為什麼（2026-12-01）:校網發布前的無障礙檢查擋「連結文字是過長的網址，讀屏會
逐字念出」（必改）。直接打檢查 API 實測:網址當連結文字，36 字擋、32 字以下過；
說明文字、小標名、只寫網域都過。承辦人選 A —— **說明當連結**:

    線上說明會報名表單：            →   [線上說明會報名表單]   （網址藏在連結裡）
    https://forms.gle/PQSt…

在排版後的 HTML 上改，不改文字:排版程式（sssh_style）會把「項目：網址」的條列
拆成兩欄表格，文字先改成 [說明](https:…) 會被冒號切壞。

連結文字從哪來（照順序，第一個有的就用）:
  1. 同一行冒號前面的字           🔗 競賽辦法與報名資訊：https://…
  2. 上一行（冒號結尾、夠短）     線上報名：⏎https://…   → 兩行併成一行
  3. 表格同一列的左欄             | 報名表 | https://… |
  4. 小標（網址是小標下第一行）   🔗【報名方式】⏎https://…
  5. 以上都沒有、網址又長 → 只寫網域（forms.gle）；短網址照舊不動
「上一行」太長或是一整句話（有逗號句號）就不拿來當連結 —— 整句變成底線連結
比網址還難讀；那一行照舊留著，連結用網域。

只做機械處理（找位置、搬字、逃逸），不判斷內容。
"""
import html as _html
import re
from urllib.parse import urlsplit

import emoji_alt

LONG_URL = 32            # 實測:32 字過、36 字擋。抓 32 以上就改，留一點餘裕
MAX_LABEL = 20           # 上一行超過這長度就當成一句話，不拿來當連結文字

_ANCHOR_RE = re.compile(
    r'(<a href="([^"]*)"[^>]*title="另開新視窗"[^>]*>)(.*?)'
    r'(<span[^>]*>（另開新視窗）</span></a>)', re.S)
_PREFIX = rf"(?:\s|{emoji_alt.EMOJI_RE.pattern})*"
_SAME_LINE_RE = re.compile(rf"^({_PREFIX})([^<>]+?)\s*[：:]\s*$")
_ONLY_PREFIX_RE = re.compile(rf"^{_PREFIX}$")
_PREV_P_RE = re.compile(rf"<p([^>]*)>({_PREFIX})([^<>]+?)\s*[：:]\s*</p>\s*<p[^>]*>$")
_PREV_H_RE = re.compile(r"<h[1-6][^>]*>([^<>]+)</h[1-6]>\s*<p[^>]*>$")
_PREV_TD_RE = re.compile(r"<td[^>]*>([^<>]+)</td>\s*<td[^>]*>$")
_SENTENCE_RE = re.compile(r"[，。；！？,;]")


def _bare(href, text):
    return _html.unescape(text).strip() == _html.unescape(href).strip()


def _host(url):
    host = urlsplit(_html.unescape(url)).netloc
    return host[4:] if host.startswith("www.") else host


def _clean(s):
    return emoji_alt.EMOJI_RE.sub("", s).strip()


def _usable(label):
    return bool(label) and len(_html.unescape(label)) <= MAX_LABEL \
        and not _SENTENCE_RE.search(label)


_TITLE_ATTR_RE = re.compile(r'title="另開新視窗"')
_TAG_RE = re.compile(r"<[^>]+>")


def describe_titles(html_text):
    """連結的 title 從「另開新視窗」改成「連結文字（另開新視窗）」。

    老師回饋（2026-12-15）：滑鼠移到連結上，提示每個都只寫「另開新視窗」，
    看不出會連去哪。連結文字本身不動。要在 `readable_links` 之後跑，
    長網址才已經換成說明文字。
    """
    def fix(m):
        head, text = m.group(1), m.group(3)
        label = _clean(_html.unescape(_TAG_RE.sub("", text)))
        if not label:
            return m.group(0)
        title = _html.escape(f"{label}（另開新視窗）", quote=True)
        return _TITLE_ATTR_RE.sub(f'title="{title}"', head, count=1) + text + m.group(4)
    return _ANCHOR_RE.sub(fix, html_text or "")


def readable_links(html_text):
    """把「網址當連結文字」的連結換成說明。網址本身（href）不動。"""
    out, pos = [], 0
    s = html_text or ""
    for m in _ANCHOR_RE.finditer(s):
        head, href, text, tail = m.group(1), m.group(2), m.group(3), m.group(4)
        if not _bare(href, text):
            continue
        done = "".join(out) + s[pos:m.start()]
        cut = done.rfind(">") + 1
        before, seg = done[:cut], done[cut:]
        label = None

        same = _SAME_LINE_RE.match(seg)
        if same and _usable(same.group(2).strip()):          # 1. 同一行
            seg, label = same.group(1), same.group(2).strip()
        elif _ONLY_PREFIX_RE.match(seg):
            prev = _PREV_P_RE.search(before)
            if prev and _usable(prev.group(3).strip()):        # 2. 上一行
                before = (before[:prev.start()] + f"<p{prev.group(1)}>")
                seg = prev.group(2) + seg.lstrip() if prev.group(2).strip() else seg
                label = prev.group(3).strip()
            elif _PREV_TD_RE.search(before):                   # 3. 表格左欄
                label = _clean(_PREV_TD_RE.search(before).group(1)) or None
            elif _PREV_H_RE.search(before):                    # 4. 小標
                label = _clean(_PREV_H_RE.search(before).group(1)) or None
        if label is None:                                      # 5. 只寫網域
            if len(_html.unescape(href)) < LONG_URL:
                continue
            label = _html.escape(_host(href)) or "連結"
        out = [before, seg, head, label, tail]
        pos = m.end()
    out.append(s[pos:])
    return "".join(out)
