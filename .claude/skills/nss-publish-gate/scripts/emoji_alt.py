"""幫公告裡的表情符號補替代說明，讓校網的無障礙檢查放行。

為什麼要有這支（2026-12-01）:校網按「發布」前多了一道無障礙檢查，
判準 1.1.1-K「文字中的表情符號沒有替代說明」—— 我們的公告每個區塊都用
表情符號開頭（announce_doc.md 規定的），於是**每一則都被擋**，程式卡在發布那步。

承辦人不想改成純文字（「讀起來很死，目標是讓人想讀而不是想跳過」），
所以留著表情符號，只在外面包一層 title。直接打校網檢查 API 實測過:
    <span title="對象">🎯</span>              → 過
    <span role="img" aria-label="對象">🎯</span> → 擋（只認 title）
    <span aria-hidden="true">🎯</span>        → 擋
    同一則漏包一個                             → 整則擋
所以這裡的規矩只有一條:**每一個都包，一個都不能漏。**

念成什麼:
    區塊小標旁的（<h3>🎯 對象</h3>、🎯【對象】）→ 念小標名「對象」
    其他（條列用的 📅 🌱）→ announce_doc.md 寫的那個詞（預設「項目」）
這是機械處理（找符號、包標籤、逃逸），不做任何內容判斷 —— 念法的那個詞
放在規格檔，承辦人改得到。
"""
import html as _html
import os
import re

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SPEC_MD = os.path.join(_BASE_DIR, "announce_doc.md")
FALLBACK_TITLE = "項目"
DEFAULT_TITLE_RE = re.compile(r"條列用的表情符號，讀屏念成「([^」]+)」")

# ── 什麼算表情符號 ─────────────────────────────────────────────────────────
#
# 只抓「畫面上會畫成彩色圖」的那些。→ ★ ■ ※ ① 這些是文字符號，包了反而讓
# 讀屏在句子中間多念一聲「項目」。
#   一定是表情符號:U+1F000 以後那一大塊，加上 BMP 裡預設就畫成圖的那幾十個
#   文字符號 + FE0F（☎️ ⚠️ ❤️）:後面那個看不見的 FE0F 就是「請畫成圖」
_VS = "️"
_ZWJ = "‍"
_SKIN = "[\U0001F3FB-\U0001F3FF]"
_ALWAYS = ("[\U0001F000-\U0001FAFF"
           "⌚⌛⏩-⏬⏰⏳◽◾☔☕"
           "♈-♓♿⚓⚡⚪⚫⚽⚾⛄⛅"
           "⛎⛔⛪⛲⛳⛵⛺⛽✅✊✋"
           "✨❌❎❓-❕❗➕-➗➰➿"
           "⬛⬜⭐⭕]")
_TEXT_DEFAULT = ("[©®‼⁉™ℹ↔-↪⌀-⏿"
                 "Ⓜ▪-◾☀-➿⤴⤵⬅-⭕"
                 "〰〽㊗㊙]")
_ONE = f"(?:{_ALWAYS}{_VS}?{_SKIN}?|{_TEXT_DEFAULT}{_VS}{_SKIN}?)"
EMOJI_RE = re.compile(
    "[0-9#*]️?⃣"                       # 1️⃣ #️⃣
    "|[\U0001F1E6-\U0001F1FF]{2}"                 # 🇹🇼（兩個區域字母一組）
    f"|{_ONE}(?:{_ZWJ}{_ONE})*")                  # 👨‍👩‍👧（零寬連接）

# 緊接在後面的【小標】（排版失敗退回純段落時，🎯【對象】還在同一行）
_BRACKET_RE = re.compile(r"\s*【([^】]+)】")
_TAG_RE = re.compile(r"(<[^>]*>)")
_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_WRAP_OPEN_RE = re.compile(r'^<span title="[^"]*">$')


def find_emoji(text):
    return EMOJI_RE.findall(text or "")


def default_title(spec_path=None):
    """規格檔裡「條列用的表情符號，讀屏念成「…」」那一行。沒寫就用「項目」。"""
    try:
        with open(spec_path or SPEC_MD, encoding="utf-8") as f:
            m = DEFAULT_TITLE_RE.search(f.read())
    except OSError:
        m = None
    return m.group(1).strip() if m and m.group(1).strip() else FALLBACK_TITLE


def _wrap(emoji, title):
    return f'<span title="{_html.escape(title, quote=True)}">{emoji}</span>'


def _wrap_text(text, default, heading):
    """一段純文字（不含標籤）裡的每個表情符號都包起來。"""
    if heading is None:
        label = ""
    else:
        label = EMOJI_RE.sub("", _html.unescape(text)).strip()

    def repl(m):
        after = _BRACKET_RE.match(text, m.end())
        if after:
            title = _html.unescape(after.group(1)).strip()
        else:
            title = label
        return _wrap(m.group(0), title or default)

    return EMOJI_RE.sub(repl, text)


def add_titles(html_text, default=None):
    """HTML 裡每個表情符號都包上 `<span title="…">`。標籤本身（含屬性）不碰。

    已經包過的不會再包一次 —— 同一份 HTML 過兩次結果一樣。
    """
    if default is None:
        default = default_title()
    parts = _TAG_RE.split(html_text or "")
    out, stack, prev_tag = [], [], ""
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            m = re.match(r"<\s*(/)?\s*([a-zA-Z0-9]+)", part)
            if m:
                name = m.group(2).lower()
                if m.group(1):
                    if name in stack:
                        while stack and stack.pop() != name:
                            pass
                elif not part.rstrip().endswith("/>"):
                    stack.append(name)
            out.append(part)
            prev_tag = part
            continue
        if _WRAP_OPEN_RE.match(prev_tag):        # 已經包過了
            out.append(part)
            prev_tag = ""
            continue
        heading = next((t for t in reversed(stack) if t in _HEADING_TAGS), None)
        out.append(_wrap_text(part, default, heading))
        prev_tag = ""
    return "".join(out)
