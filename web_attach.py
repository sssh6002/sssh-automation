"""校網公告的附件:fork 這邊自己上傳，名稱用公文寫的。

為什麼有這支（2026-12-01）:
  1. **名稱** —— 原本附件在校網上顯示成 `29983120_11531179692_ATTCH1.pdf`。
     校網發布前的無障礙檢查（2.4.4）擋這種看不出是什麼的名稱，要的是
     「114學年度新生入學須知（PDF）」這種:**寫出是什麼文件，再註明格式**。
     承辦人選的取名方式:用公文「附件：」那行寫的名稱；拆不準就退回「活動名 附件N」。
  2. **多個附件只剩一個** —— 原本那支（document_closure_post_web._submit_announcement）
     上傳後會刪掉「file 欄是空的」那幾列，用意是清掉自動長出來的空白必填列。
     但校網一次收多個檔時，第 2 個以後那幾列的 file 欄**本來就是空的**（檔案存在
     站台自己的狀態裡），於是一起被刪 —— 實測上傳 2 個剩 1 個；校網上
     「116年度無人機寒假營隊」本機有 2 個附件，線上只有 1 個。

原本那支是系管師的，不改。所以在 post_web_batch.own_attachments() 裡:
叫它的時候**不給附件**（它就不上傳也不刪），等它填完表、按「發布」前
（它會呼叫 `_read_board_name`）再由這裡上傳、命名、**讀回來驗**。
對不上就丟例外 —— 原本那支會接住、印 STOP、不按發布。寧可不貼，也不要缺附件。

取名是機械處理（剝掉檔名、份數、「如主旨」這類空話），不判斷內容。
"""
import glob
import os
import re
import time

_EXTS = r"pdf|odt|ods|odp|docx?|xlsx?|pptx?|jpe?g|png|gif|bmp|svg|webp|zip|7z|rar|dm|txt|mp3|mp4"
_EXT_RE = re.compile(rf"\.(?:{_EXTS})$", re.I)
# 括號裡列的是原始檔名（含副檔名）—— 那是給機關看的，不是名稱
_FILE_PAREN_RE = re.compile(rf"\s*[（(]([^（）()]*\.(?:{_EXTS})[^（）()]*)[)）]", re.I)
_COUNT_RE = re.compile(r"\s*各?\s*[0-9０-９一二三四五六七八九十乙壹]+\s*[份張件本則冊]$")
# 「如主旨」「如文」「如說明四」「詳附件」—— 等於沒寫
_USELESS_RE = re.compile(r"^(?:如|詳)(?:主旨|文|說明[一二三四五六七八九十0-9０-９]*|附件|件|上|附)?$")
_LINE_RE = re.compile(r"^\s*附件\s*[：:]\s*(.*?)\s*$", re.M)
# 公文系統自動取的檔名（…_ATTCH1、…_ATTACH1、…doc1_Attach1）
_RAW_RE = re.compile(r"ATTA?CH\d*", re.I)
# 檔名前面的流水號、文號（0019706_、1151200796_3_、A095M0000Q_1150500303_）
_CODE_PREFIX_RE = re.compile(r"^(?:[A-Za-z0-9]*\d[A-Za-z0-9]*[_\-])+")
_CJK_RE = re.compile(r"[一-鿿]")
_TYPE_RE = re.compile(r"^【[^】]*】")


def _tidy(s):
    s = _EXT_RE.sub("", s.strip())
    s = _COUNT_RE.sub("", s)
    return s.strip(" .。．,，、")


def attach_line(extract_dir):
    """公文本文裡「附件：」那行冒號後面的字。找不到回 ""。"""
    for p in sorted(glob.glob(os.path.join(extract_dir, "*內容.txt"))):
        try:
            with open(p, encoding="utf-8") as f:
                m = _LINE_RE.search(f.read())
        except OSError:
            continue
        if m:
            return m.group(1)
    return ""


def doc_name(line):
    """「附件：實施計畫1份 (xxx_ATTACH1.pdf)」→「實施計畫」。沒有實質名稱回 None。"""
    s = _LINE_RE.sub(r"\1", line or "")
    s = _tidy(_FILE_PAREN_RE.sub("", s))
    if not s or _USELESS_RE.match(s) or not re.search(r"[一-鿿A-Za-z]", s):
        return None
    return s


def _readable_filename(name):
    """原始檔名裡看得懂的那段（剝掉前面的流水號）。看不懂回 None。"""
    stem = _CODE_PREFIX_RE.sub("", _EXT_RE.sub("", name.strip()))
    stem = _tidy(stem)
    if not stem or _RAW_RE.search(stem) or not _CJK_RE.search(stem):
        return None
    return stem


def paren_name(line):
    """括號裡只列一個原始檔名、而且看得懂時，拿它當名稱。"""
    m = _FILE_PAREN_RE.search(line or "")
    if not m:
        return None
    parts = [x for x in re.split(r"[、,，]", m.group(1)) if x.strip()]
    if len(parts) != 1:
        return None
    return _readable_filename(parts[0])


def _own_name(basename):
    """承辦人自己改過名的檔（不是公文系統取的 ATTCH 名）—— 用他取的。"""
    if _RAW_RE.search(basename):
        return None
    return _readable_filename(basename)


def _activity(title):
    s = _TYPE_RE.sub("", (title or "").strip()).strip()
    return s[:40] or "公告"


def display_names(extract_dir, files, title):
    """{檔名: 校網上顯示的名稱}。名稱一律「名稱（格式）」。

    只有一個檔:公文「附件：」那行 → 括號裡看得懂的原始檔名 → 活動名 附件。
    好幾個檔:公文裡那串名字跟檔案的對應拆不準（順序常常不同），一律
    「活動名 附件N」—— 除非承辦人自己改過檔名。
    """
    line = attach_line(extract_dir)
    single = len(files) == 1
    out, used = {}, set()
    for i, path in enumerate(files, 1):
        base = os.path.basename(path)
        name = _own_name(base)
        if not name and single:
            name = doc_name(line) or paren_name(line)
        if not name:
            name = f"{_activity(title)} 附件{'' if single else i}"
        ext = os.path.splitext(base)[1].lstrip(".").upper() or "檔案"
        full = f"{name}（{ext}）"
        if full in used:                     # 同名讀屏分不出來（2.4.4-H）
            full = f"{name} {i}（{ext}）"
        used.add(full)
        out[base] = full
    return out


# ── 在校網表單上傳 ────────────────────────────────────────────────────────
#
# 2026-12-01 在真的校網表單上用假檔實測（按取消、沒發布）得到的做法:
#   · **一次加一個檔**。一次 send_keys 多個檔時，站台用毫秒時間當每列的 id，
#     同一毫秒長出來的兩列 id 一樣 —— 畫面上的欄位跟資料就對不起來了
#     （實測第 2 列被填成第 3 個檔的名字）。分開加，id 就各不相同。
#   · **名稱寫進站台自己的資料**（rawData.attachs[].name，照原始檔名 ori_name 對）。
#     畫面上的「輸入檔案名稱」欄跟著它變；按「發布」時送出去的也是這份。
#     照畫面上的欄位對不行:檔名那格顯示的是名稱，改完就認不出是哪個檔了。
#   · 讀不到站台的資料（站台改版）就停，不猜。

_CLICK_JS = """
for (const b of document.querySelectorAll(arguments[1])) {
    if ((b.innerText||'').trim() === arguments[0]) { b.click(); return true; }
} return false;"""

_STATE_JS = """
var vm = null;
for (var n = document.querySelector('[id^=attachUpload_]'); n; n = n.parentElement) {
    if (n.__vue__) { vm = n.__vue__; break; }
}
for (var v = vm; v; v = v.$parent) {
    var d = v.$data && v.$data.rawData;
    if (d && Array.isArray(d.attachs)) return d.attachs;
}
return null;"""

# [{id, label(原始檔名), name(顯示名稱)}]；讀不到站台的資料回 null
_READ_ROWS_JS = """// READ_ROWS
var at = (function(){""" + _STATE_JS + """})();
if (!at) return null;
return at.map(function (a) {
    return {id: String(a.id), label: a.ori_name || '', name: a.name || ''};
});"""

# 還沒放檔案的那一列的 id；沒有就回 null（要先按「附件」→「新增檔案」）
_EMPTY_ROW_JS = """// EMPTY_ROW
var at = (function(){""" + _STATE_JS + """})();
if (!at) return null;
for (var a of at) {
    if (!a.ori_name && document.getElementById('attachUpload_' + a.id)) return String(a.id);
}
return null;"""

# 名稱寫進站台的資料，照原始檔名對
_SET_NAMES_JS = """// SET_NAMES
var want = arguments[0];
var at = (function(){""" + _STATE_JS + """})();
if (!at) return false;
for (var a of at) { if (a.ori_name && (a.ori_name in want)) a.name = want[a.ori_name]; }
return true;"""

# 清掉沒放檔案的空白列（必填，留著會擋發布）。**不能**用畫面上 file 欄空不空判斷
# —— 原本那支就栽在這裡，見檔頭第 2 點。
_REMOVE_EMPTY_JS = """// REMOVE_EMPTY
var at = (function(){""" + _STATE_JS + """})();
if (!at) return 0;
var n = 0;
for (var a of at.slice()) {
    if (a.ori_name) continue;
    var u = document.getElementById('attachUpload_' + a.id);
    var btn = u && u.closest('.file-inline') && u.closest('.file-inline').querySelector('.customfile-remove');
    if (btn) { btn.click(); n++; }
}
return n;"""


def _rows(driver):
    rows = driver.execute_script(_READ_ROWS_JS)
    if rows is None:
        raise RuntimeError("讀不到校網表單的附件資料（站台可能改版）—— 這一筆不發布")
    return [r for r in rows if r.get("label")]


def _wait(cond, wait):
    deadline = time.time() + wait
    while True:
        got = cond()
        if got or time.time() >= deadline:
            return got
        time.sleep(0.5)


def upload(driver, files, names, wait=10.0):
    """一個一個上傳 files、照 names 命名，讀回來驗。少一個、名字不對都丟 RuntimeError。"""
    from selenium.webdriver.common.by import By
    want = [os.path.basename(p) for p in files]
    for path, base in zip(files, want):
        row = driver.execute_script(_EMPTY_ROW_JS)
        if not row:
            driver.execute_script(_CLICK_JS, "附件", "button,a")
            time.sleep(0.8)
            driver.execute_script(_CLICK_JS, "新增檔案", "button,a,li,div,span")
            row = _wait(lambda: driver.execute_script(_EMPTY_ROW_JS), wait)
        if not row:
            raise RuntimeError(f"附件欄位沒有長出來（{base}）—— 這一筆不發布")
        driver.find_element(By.ID, f"attachUpload_{row}").send_keys(path)
        if not _wait(lambda: base in {r["label"] for r in _rows(driver)}, wait):
            raise RuntimeError(f"附件沒有放上去:{base} —— 這一筆不發布")

    removed = driver.execute_script(_REMOVE_EMPTY_JS) or 0
    if removed:
        print(f"[web_attach] 移除空白附件列 {removed} 個")
    if not driver.execute_script(_SET_NAMES_JS, names):
        raise RuntimeError("讀不到校網表單的附件資料（站台可能改版）—— 這一筆不發布")
    time.sleep(0.5)

    rows = _rows(driver)
    labels = [r["label"] for r in rows]
    missing = [n for n in want if n not in labels]
    extra = [n for n in labels if n not in want]
    dup_ids = len({r["id"] for r in rows}) != len(rows)
    wrong = [f"{r['label']}=「{r['name']}」" for r in rows
             if r["label"] in names and r["name"] != names[r["label"]]]
    if missing or extra or wrong or dup_ids:
        raise RuntimeError(
            "附件上傳後對不上 —— 這一筆不發布。"
            + (f" 少了:{'、'.join(missing)}" if missing else "")
            + (f" 多了:{'、'.join(extra)}" if extra else "")
            + (" 有兩列 id 重複" if dup_ids else "")
            + (f" 名稱沒填進去:{'、'.join(wrong)}" if wrong else ""))
    for r in rows:
        print(f"[web_attach] 附件 {r['label']} → 「{r['name']}」")
