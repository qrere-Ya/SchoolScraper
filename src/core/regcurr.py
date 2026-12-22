"""從實踐大學課程計畫網站抓取「管理學院 資訊科技與管理學系 日間學士班」各屆應修學分。

流程：索引頁 → 該學年度頁 → 找出資管系學士班 PDF → 解析「學分數規範」區塊。

連結在各學年度頁面有三種形式（已用 106–115 的真實頁面核對）：
  1. 111–115（以及 110 的部分連結）：檔名 280_A_{學年}_{日期}.pdf
  2. 108–109：檔名是亂數，但 title="日資管"、name="學士班"
  3. 106–107：只有文字連結「資訊科技與管理學系」。日間學士班的連結排在最前面，
     之後才是進修學制與碩士班（106 學年度頁面上只剩碩士班的檔案，會在內容檢查被拒收）。

PDF 內容有三種情況：
  - 108–109：pypdf 可直接讀出整行文字。
  - 110–115：pypdf 會把每個符號拆成獨立一行，所以解析前先移除所有空白與換行。
  - 107：字型沒有 Unicode 對照表，文字層是亂碼，解析不到區塊 → 視為失敗，退回內建種子規則。
解析不到足夠欄位、或內容是碩士班，一律回傳 None，由 rules.resolve_rules 退回快取／種子。
"""
import io
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from src.core import depts

INDEX_URL = "https://regcurr.usc.edu.tw/p/412-1059-416.php?Lang=zh-tw"
DEPT_CODE = "280"      # 資訊科技與管理學系
DEGREE_CODE = "A"      # 日間學士班
DEPT_NAME = "資訊科技與管理學系"
HEADERS = {"User-Agent": "Mozilla/5.0 (SchoolScraper rules fetcher)"}

# 「校訂必修」在 106、107 是把通識（博雅精選）合併計算，數值 ≥ 這個門檻就視為合併計算
COMMON_TOTAL = 28

_C = r"[:：]?"
FIELD_PATTERNS = {
    "校必": ([re.compile(r"校(?:訂)?必(?:修)?" + _C + r"(\d{1,3})學分")], (6, 40)),
    "院必": ([re.compile(r"院(?:訂)?必(?:修)?" + _C + r"(\d{1,3})學分")], (0, 50)),
    "系必": ([re.compile(r"系(?:訂)?必(?:修)?" + _C + r"(\d{1,3})學分")], (10, 90)),
    "系選": ([re.compile(r"(?:本系)?專業選修最低" + _C + r"(\d{1,3})學分"),
              re.compile(r"(?:系選|本系專業選修)[^\d]{0,10}?(\d{1,3})學分")], (0, 70)),
    "選修": ([re.compile(r"選修學分數" + _C + r"(\d{1,3})學分"),
              re.compile(r"(?<![系專業])(?:自由選修|總選修|選修學分|選修)[^\d]{0,14}?(\d{1,3})學分")], (0, 80)),
}
GE_PATTERN = re.compile(r"(?:興趣自選|博雅精選|通識)(?:最低)?" + _C + r"(\d{1,2})學分")
TOTAL_PATTERNS = [re.compile(r"畢業總學分(?:最低)?" + _C + r"(\d{2,3})"),
                  re.compile(r"(?:畢業(?:最低)?(?:總)?學分(?:數)?|最低畢業學分)[^\d]{0,12}?(\d{2,3})")]
GROUP_REQ_PATTERN = re.compile(r"分組必修" + _C + r"(\d{1,3})學分")
MIN_FIELDS = 3  # 校必/院必/系必至少要解析到這麼多欄位才採用


def _get(url, timeout):
    r = requests.get(url, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return r


def find_year_page(year, timeout=8, max_pages=5):
    """在索引頁（含分頁）找 「{year}學年度入學」 的連結。新學年度加入後自動出現。"""
    seen, queue = set(), [INDEX_URL]
    while queue and len(seen) < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        soup = BeautifulSoup(_get(url, timeout).text, "lxml")
        for a in soup.find_all("a", href=True):
            if f"{year}學年度入學" in a.get_text(strip=True) or f"{year}學年度入學" in (a.get("title") or ""):
                return urljoin(url, a["href"])
        for a in soup.find_all("a", href=True):  # 分頁連結
            if "412-1059-416" in a["href"]:
                nxt = urljoin(url, a["href"])
                if nxt not in seen:
                    queue.append(nxt)
    return None


def _is_pdf(a):
    return a["href"].lower().split("?")[0].endswith(".pdf")


def find_pdf_url(page_url, year, timeout=8, html=None, dept=DEPT_CODE):
    """回傳該學年度指定學系（預設資管系）日間學士班 PDF 的網址；找不到回傳 None。html 參數供測試直接傳入頁面內容。"""
    soup = BeautifulSoup(html if html is not None else _get(page_url, timeout).text, "lxml")
    pdfs = [a for a in soup.find_all("a", href=True) if _is_pdf(a)]

    # 1. 檔名規則 {系所代碼}_A_{學年}_{日期}（同學年有多個版本時取日期最新）
    pat = re.compile(rf"/{dept}_{DEGREE_CODE}_{year}_(\d{{8}})")
    best = None
    for a in pdfs:
        m = pat.search(a["href"])
        if m and (best is None or m.group(1) > best[0]):
            best = (m.group(1), urljoin(page_url, a["href"]))
    if best:
        return best[1]
    if dept != DEPT_CODE:      # 以下兩種舊版連結寫法只核對過資管系；其他學系找不到就回傳 None，改用本機種子
        return None

    # 2. title="日資管" 且 name="學士班"（108、109）
    for a in pdfs:
        if (a.get("title") or "").strip() == "日資管" and (a.get("name") or "").strip() == "學士班":
            return urljoin(page_url, a["href"])

    # 3. 純文字連結：頁面上排在最前面的「資訊科技與管理學系」是日間學士班（106、107）
    for a in pdfs:
        if a.get_text(strip=True) == DEPT_NAME:
            return urljoin(page_url, a["href"])
    return None


def pdf_text(pdf_bytes):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join((p.extract_text() or "") for p in reader.pages)


def _flatten(text):
    return re.sub(r"\s+", "", text or "")


def _requirement_block(flat):
    """取出「學分數規範」到「實習學分說明」之間的文字；找不到就整份文字當範圍。"""
    # 從 (1) 畢業總學分 開始；OCR 可能把標題「學分數規範」排在區塊中間，所以不以標題為起點
    start = flat.find("畢業總學分")
    if start < 0:
        start = flat.find("學分數規範")
    if start < 0:
        return flat
    end = flat.find("實習學分說明", start)
    return flat[start:end] if end > start else flat[start:start + 400]


def detect_scope(flat, name=DEPT_NAME):
    """依標題「{學系名稱}…學士班／碩士班」判斷這份 PDF 的學制（pypdf 輸出的標題位置不固定，所以全文搜尋）。"""
    if re.search(re.escape(name) + r"(?:日間學制)?學士班", flat):
        return "bachelor"
    if re.search(re.escape(name) + r"(?:日間學制)?(?:碩士|博士)", flat):
        return "master"
    return "unknown"


def parse_requirements(text, dept_name=DEPT_NAME):
    """從 PDF 純文字解析總學分欄位。回傳 dict（可能只含部分欄位）。"""
    flat = _flatten(text)
    block = _requirement_block(flat)
    req, found = {}, []
    for key, (pats, (lo, hi)) in FIELD_PATTERNS.items():
        done = False
        for pat in pats:
            for m in pat.finditer(block):
                v = int(m.group(1))
                if lo <= v <= hi:
                    req[key] = v
                    found.append(key)
                    done = True
                    break
            if done:
                break
    out = {"req": req, "parsed_fields": found, "scope": detect_scope(flat, dept_name)}
    for pat in TOTAL_PATTERNS:
        m = pat.search(block)
        if m and 100 <= int(m.group(1)) <= 160:
            out["graduation_total"] = int(m.group(1))
            break
    m = GE_PATTERN.search(block)
    if m and 0 < int(m.group(1)) <= 30:
        out["ge"] = {"total": int(m.group(1))}
    # 校必 ≥ 28 代表它把通識（興趣自選／博雅精選）合併計算（106、107 學年度）
    out["school_required_includes_ge"] = bool(req.get("校必", 0) >= COMMON_TOTAL)

    # 媒體傳達設計學系另有「學籍分組必修」，在校務系統裡一樣是必修，併入系必
    m = GROUP_REQ_PATTERN.search(block)
    if m and "系必" in req and 0 < int(m.group(1)) <= 40:
        out["group_required"] = int(m.group(1))
        req["系必"] += out["group_required"]

    out["sum_check"] = _sum_check(out)
    return out


def _sum_check(parsed):
    """各項應修學分加總是否等於畢業總學分。官方計畫表的欄位彼此獨立，加總剛好等於總學分，
    所以這是不必人工比對就能抓到解析錯誤的客觀檢查。欄位不足時回傳 None（無法判斷）。"""
    req, total = parsed.get("req", {}), parsed.get("graduation_total")
    if not total or any(k not in req for k in ("校必", "院必", "系必", "選修")):
        return None
    ge = 0 if parsed.get("school_required_includes_ge") else parsed.get("ge", {}).get("total", 0)
    s = req["校必"] + req["院必"] + req["系必"] + req["選修"] + ge
    return {"sum": s, "total": total, "ok": s == total}


def fetch_rules(year, timeout=8, dept=DEPT_CODE):
    """抓取並解析指定學年度、學系的規則；任何一步失敗回傳 None（例外由呼叫端處理）。"""
    page = find_year_page(year, timeout)
    if not page:
        return None
    pdf = find_pdf_url(page, year, timeout, dept=dept)
    if not pdf:
        return None
    parsed = parse_requirements(pdf_text(_get(pdf, timeout * 3).content), depts.name_of(dept) or DEPT_NAME)
    if parsed["scope"] == "master":   # 106 學年度頁面上資管系只有碩士班檔案
        return None
    core = [k for k in ("校必", "院必", "系必") if k in parsed["parsed_fields"]]
    if len(core) < MIN_FIELDS or "graduation_total" not in parsed:
        return None
    return finalize(parsed, year, dept, pdf)


def finalize(parsed, year, dept, pdf_url):
    """補上來源資訊；verified 只在「各項加總＝畢業總學分」時為真，否則附註提醒核對。"""
    chk = parsed.get("sum_check")
    ok = bool(chk and chk["ok"])
    parsed.update(year=year, dept_code=dept, source_url=pdf_url, verified=ok,
                  verified_method="pypdf+sum-check" if ok else "pypdf")
    if not ok:
        parsed["check_note"] = (f"各項學分加總（{chk['sum']}）與畢業總學分（{chk['total']}）對不上，解析結果可能有誤，請核對官方 PDF。"
                                if chk else "無法用學分加總驗證這份規則，請核對官方 PDF。")
    return parsed
