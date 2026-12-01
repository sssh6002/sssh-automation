"""按「發布」後等表單真的關掉；被校網的檢查面板擋下就把原因印出來。

為什麼（2026-12-01）:5 筆貼到第 2 筆（附件是 .odt）停下，log 只寫「發布後表單仍在」。
事後把同一則放進表單、直接跑校網自己的發布關卡（ctPublishGate.run）→ 放行，
什麼問題都沒有。校網原始碼寫明:附件是「按發布才上傳」，檢查在伺服器上的那份跑、
每次重檢、不吃快取。原本那支（document_closure_post_web._submit_announcement）
按完發布只 `time.sleep(3)` 就看標題框還在不在 —— 檢查還沒跑完就判失敗、關掉分頁。
（後記:同日第二次實跑，等待加上去之後抓到真正的原因 —— 個資審查讀不懂 .odt，
跳面板要人確認。承辦人決定這種可以代按，規則放 web_gate.yaml，見 overridable()。）

原本那支是系管師的，不改。post_web_batch.patient_publish() 讓它按完發布後
「看標題框還在不在」的那一次查詢改成**等到表單關掉**；中途跳出檢查面板就照抄
面板上的字到 log，讓這一筆照樣停下（不按「仍要存檔」—— 那是承辦人的決定）。
"""
import os
import re
import time
import zipfile

import yaml

TITLE_SEL = '[id^="ct-title-"]'

# 表單還在不在；校網的檢查面板（有「仍要存檔」「先不存檔」那個）有沒有跳出來、寫什麼
# 面板是 <aside class="nss-a11y-panel">（2026-12-01 實機看到的）。按鈕那一列
# （nss-a11y-ft）只有「重新檢查 先不存檔 仍要存檔」，要往上拿整個面板才有原因。
# 面板一次只顯示一個分頁（無障礙／個資審查），另一頁的「n 個」在面板最上面。
_STATE_JS = """// GATE_STATE
var form = !!document.querySelector('[id^="ct-title-"]');
var panel = document.querySelector('aside.nss-a11y-panel');
if (!panel || !panel.offsetParent) {
    panel = null;
    for (var b of document.querySelectorAll('button,a')) {
        if ((b.innerText || '').trim() === '仍要存檔' && b.offsetParent) {
            panel = b.closest('aside') || b.parentElement; break;
        }
    }
}
return {form: form, drawer: panel ? (panel.innerText || '').slice(0, 3000) : ''};"""


_CLICK_ANYWAY_JS = """// CLICK_ANYWAY
var panel = document.querySelector('aside.nss-a11y-panel') || document;
for (var b of panel.querySelectorAll('button,a')) {
    if ((b.innerText || '').trim() === '仍要存檔' && b.offsetParent) { b.click(); return true; }
}
return false;"""


HUMAN_TIMEOUT = 180     # 面板要人判斷時，等承辦人按的秒數
_GONE_POLLS = 3         # 面板連續消失幾次才算按了「先不存檔」


def wait_after_publish(driver, timeout=120.0, every=1.0, decide=None, human_timeout=None):
    """按完發布後輪詢。回 (狀態, 面板文字):
    closed  表單關掉了（發布成功）
    blocked 跳出檢查面板（文字是面板上寫的）
    timeout 等太久，表單還在

    `decide(面板文字) -> (可以代按?, 理由)`:給了就問它要不要代按「仍要存檔」。
    **最多代按一次** —— 按了之後面板又跳出來，就改成等人按。

    不能代按的面板:**停在那裡等承辦人自己在 Chrome 按**（最多 human_timeout 秒）。
      按「仍要存檔」→ 表單關掉 → closed
      按「先不存檔」→ 面板收起、表單還在（連續幾次都這樣）→ declined
      都沒按 → blocked
    """
    if human_timeout is None:
        human_timeout = HUMAN_TIMEOUT
    deadline = time.time() + timeout
    clicked = False
    asked_at, text, gone = None, "", 0        # 等人按的那段
    while True:
        st = driver.execute_script(_STATE_JS) or {}
        if not st.get("form", True):
            return "closed", ""
        if asked_at is not None:               # ── 等承辦人按 ──
            if st.get("drawer"):
                gone = 0
            else:
                gone += 1                      # 「重新檢查」會閃一下，連續幾次才算
                if gone >= _GONE_POLLS:
                    print("[site_gate] 承辦人按了「先不存檔」—— 這一筆不發布。")
                    return "declined", text
            if time.time() - asked_at >= human_timeout:
                print(f"[site_gate] 等了 {human_timeout} 秒沒有人按 —— 這一筆不發布。")
                return "blocked", text
            time.sleep(every)
            continue
        if st.get("drawer"):
            text = st["drawer"]
            ok, why = decide(text) if (decide and not clicked) else (False, "")
            if ok:
                print("[site_gate] ⚠️ 校網檢查面板只有可代按的提醒，代按「仍要存檔」:")
                _print_panel(text)
                print(f"[site_gate]    理由:{why}")
                clicked = True
                if not driver.execute_script(_CLICK_ANYWAY_JS):
                    return "blocked", text
            else:
                if why:
                    print(f"[site_gate]    （不代按「仍要存檔」:{why}）")
                if human_timeout <= 0:
                    return "blocked", text
                print("[site_gate] ✋ 校網檢查面板跳出來了，要你判斷。面板上寫:")
                _print_panel(text)
                print(f"[site_gate] 👉 請到 Chrome 視窗看過後按「仍要存檔」或「先不存檔」"
                      f"（等你 {human_timeout // 60} 分鐘）。")
                asked_at = time.time()
                time.sleep(every)
                continue
        if time.time() >= deadline:
            return "timeout", ""
        time.sleep(every)


def _print_panel(text):
    for line in [ln.strip() for ln in text.splitlines() if ln.strip()][:40]:
        print(f"[site_gate]    {line}")


# ── 哪些提醒可以代按（web_gate.yaml）────────────────────────────────────────

RULES_YAML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_gate.yaml")
_COUNT_RE = {k: re.compile(rf"{k}\s*(沒問題|(\d+)\s*個)") for k in ("無障礙", "個資審查")}
_UNREADABLE_RE = re.compile(
    r"附件「([^」]+)」沒有檢查到檔案內容：個資檢查判斷不出這個檔案的類型")
_FMT_RE = re.compile(r"（([A-Za-z0-9]+)）\s*$")
# 本機自己掃（校網沒掃到的那份）。只抓「看格式就確定」的:手機、身分證字號
_PII = [("手機號碼", re.compile(r"09\d{2}[-\s]?\d{3}[-\s]?\d{3}")),
        ("身分證字號", re.compile(r"\b[A-Z][12]\d{8}\b"))]


def load_rules(path=None):
    try:
        with open(path or RULES_YAML, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except (OSError, yaml.YAMLError):
        return {}                       # 讀不到 = 什麼都不代按


def _count(text, key):
    m = _COUNT_RE[key].search(text)
    if not m:
        return None
    return 0 if m.group(1) == "沒問題" else int(m.group(2))


# ── 讀附件的字（本機自己看，校網看過的同一份）──────────────────────────────

def _odt_text(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8", "replace")
    return re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", xml))


def _docx_text(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = xml.replace("</w:p>", "\n")
    return re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", xml))


def _pdf_text(path):
    from pypdf import PdfReader
    return "\n".join((pg.extract_text() or "") for pg in PdfReader(path).pages)


def _plain_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


_READERS = {"odt": _odt_text, "docx": _docx_text, "pdf": _pdf_text,
            "txt": _plain_text, "md": _plain_text, "csv": _plain_text}


def file_text(path):
    """附件的文字。圖片之類讀不了的回 None；該讀得了卻壞掉的丟例外。"""
    reader = _READERS.get(os.path.splitext(path)[1].lower().lstrip("."))
    return reader(path) if reader else None


# ── 解析面板 ───────────────────────────────────────────────────────────────
#
# 個資審查那一頁的每一張卡（2026-12-01 實機看到的寫法）:
#   附件「…（ODT）」沒有檢查到檔案內容：個資檢查判斷不出這個檔案的類型…   讀不懂
#   附件的檔案內容疑似有個資：                                          附件裡抓到
#   ・姓名（很可能）：樂益文
#   ・出生日期（可能）：2016年、2021年
#   這裡疑似有Email（很可能）：nuac1010@gmail.com                       內文裡抓到
# 卡數要跟上方「個資審查 N 個」一樣；對不上表示有沒看懂的卡 → 不代按。

class Finding:
    def __init__(self, kind, values):
        self.kind, self.values = kind, values


class Card:
    def __init__(self, kind, name="", findings=None):
        self.kind, self.name, self.findings = kind, name, findings or []


_ITEM_RE = re.compile(r"^(?:・|這裡疑似有)\s*([^（(：:\s]+)\s*[（(][^）)]*[）)]\s*[：:]\s*(.+)$")


def parse_cards(text):
    cards = []
    for raw in text.splitlines():
        line = raw.strip()
        m = _UNREADABLE_RE.search(line)
        if m:
            cards.append(Card("unreadable", name=m.group(1)))
            continue
        if line.startswith("附件的檔案內容疑似有個資"):
            cards.append(Card("findings"))
            continue
        m = _ITEM_RE.match(line)
        if not m:
            continue
        values = [v.strip() for v in re.split(r"[、，,]", m.group(2)) if v.strip()]
        f = Finding(m.group(1), values)
        if line.startswith("這裡疑似有"):
            cards.append(Card("findings", findings=[f]))
        elif cards and cards[-1].kind == "findings":
            cards[-1].findings.append(f)
        else:                                   # 「・」前面沒有卡頭 → 看不懂
            cards.append(Card("unknown"))
    return cards


# ── 誤判規則（web_gate.yaml 的「個資誤判規則」）──────────────────────────────

_CJK_RUN = re.compile(r"[一-鿿]*")
_NEAR_RE = re.compile(r"^(前面|前後)\s*(\d+)\s*字內有$")


def _cond_ok(key, words, text, start, end):
    words = [str(w) for w in (words or [])]
    if key == "緊接在後":
        # 後面直接連著的中文字裡、**第 1～2 個字起**就是這些字（樂益文|創股份有限公司）。
        # 中間有空白或標點就不算 —— 「王小明 南門國中」是人名接學校，不是公司名被切開
        run = _CJK_RUN.match(text, end).group(0)
        return any(run.find(w) in (0, 1) for w in words)
    m = _NEAR_RE.match(key)
    if not m:
        return False                            # 看不懂的條件 = 不成立
    n = int(m.group(2))
    if m.group(1) == "前面":
        window = text[max(0, start - n):start]
    else:
        window = text[max(0, start - n):end + n]
    return any(w in window for w in words)


def _rule_ok(rule, text, start, end):
    conds = (rule or {}).get("條件") or []
    if not conds:
        return False
    for c in conds:
        if not isinstance(c, dict) or not c:
            return False
        for key, words in c.items():
            if not _cond_ok(str(key), words, text, start, end):
                return False
    return True


def _explain(kind, value, texts, rules):
    """這個值的**每一處出現**都被某條規則解釋掉嗎？回 (可以?, 說明)。"""
    chars = [re.escape(ch) for ch in value if not ch.isspace()]
    pat = re.compile(r"\s*".join(chars))
    hits = [(t, m) for t in texts for m in pat.finditer(t)]
    if not hits:
        return False, f"{kind}「{value}」在內文和附件裡找不到，沒辦法確認"
    used = []
    for t, m in hits:
        rule = next((r for r in rules if _rule_ok(r, t, m.start(), m.end())), None)
        if rule is None:
            ctx = re.sub(r"\s+", " ", t[max(0, m.start() - 15):m.end() + 15])
            return False, f"{kind}「{value}」有一處不像誤判:…{ctx}…"
        if rule.get("說明") not in used:
            used.append(rule.get("說明"))
    return True, f"{kind}「{value}」:{'；'.join(str(u) for u in used)}"


def overridable(text, rules, files, body=""):
    """面板上每一條提醒都能代按嗎？回 (可以?, 理由)。拿不準一律不行。"""
    if _count(text, "無障礙") != 0:
        return False, "無障礙有問題（或讀不出幾個）"
    n = _count(text, "個資審查")
    cards = parse_cards(text)
    if not n or n != len(cards) or any(c.kind == "unknown" for c in cards):
        return False, f"個資審查有看不懂的提醒（面板說 {n} 個，看懂 {len(cards)} 個）"

    allowed = {str(x).lower().lstrip(".") for x in
               (rules.get("讀不懂內容可代按的附件格式") or [])}
    fp_rules = rules.get("個資誤判規則") or {}
    never = {str(x) for x in (rules.get("永不代按的個資類型") or [])}

    # 本機讀得到的字:內文＋每個附件（圖片讀不了就跳過，校網自己掃過）
    texts = [body or ""]
    for path in files or []:
        try:
            t = file_text(path)
        except Exception as e:
            return False, f"本機打不開 {os.path.basename(path)} 自己檢查（{type(e).__name__}）"
        if t is not None:
            texts.append(t)

    reasons = []
    for c in cards:
        if c.kind == "unreadable":
            m = _FMT_RE.search(c.name)
            if not m or m.group(1).lower() not in allowed:
                return False, f"附件「{c.name}」讀不懂，格式不在 web_gate.yaml 允許的清單"
            reasons.append(f"附件「{c.name}」個資審查讀不懂（格式在允許清單）")
            continue
        for f in c.findings:
            vals = "、".join(f.values)
            if f.kind in never:
                return False, f"{f.kind}「{vals}」屬於永不代按的類型"
            kind_rules = fp_rules.get(f.kind) or []
            if not kind_rules:
                return False, f"{f.kind}「{vals}」沒有對應的誤判規則"
            for v in f.values:
                ok, why = _explain(f.kind, v, texts, kind_rules)
                if not ok:
                    return False, why
                reasons.append(why)

    # 規則都過了，最後一道:本機掃一遍手機、身分證字號（校網沒看到或沒報的那種）
    for t in texts:
        for label, rx in _PII:
            hit = rx.search(t)
            if hit:
                return False, f"本機檢查找到疑似{label}「{hit.group(0)}」"
    return True, "；".join(dict.fromkeys(reasons)) + "；本機掃過沒有手機號碼／身分證字號"


def report(status, text, waited_hint=""):
    if status == "blocked":
        print("[site_gate] ⛔ 校網發布前的檢查擋下來了，面板上寫:")
        for line in [ln.strip() for ln in text.splitlines() if ln.strip()][:40]:
            print(f"[site_gate]    {line}")
    elif status == "timeout":
        print(f"[site_gate] ⛔ 按了發布之後等{waited_hint}表單還在，也沒看到檢查面板。")
