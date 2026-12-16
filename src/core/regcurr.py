"""從實踐大學課程計畫網站抓取「管理學院 資訊科技與管理學系 學士班」各屆應修學分。

流程：索引頁 → 該學年度頁 → 找出 {系所代碼}_A_{學年}_{日期}.pdf → 解析總學分欄位。
PDF 的表格擷取後排版會亂，所以只用關鍵字比對「總學分」欄位，並做合理範圍檢查；
解析不到足夠欄位就視為失敗，由 rules.resolve_rules 退回快取／種子。
"""
import io
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

INDEX_URL = "https://regcurr.usc.edu.tw/p/412-1059-416.php?Lang=zh-tw"
DEPT_CODE = "280"      # 資訊科技與管理學系
DEGREE_CODE = "A"      # 學士班
HEADERS = {"User-Agent": "Mozilla/5.0 (SchoolScraper rules fetcher)"}

# 欄位 → (正則, 合理範圍)。數字必須緊鄰「學分」，降低誤抓。
_N = r"[^\d\n]{0,14}?(\d{1,3})\s*學分"
FIELD_PATTERNS = {
    "校必": (re.compile(r"校(?:訂)?必(?:修)?" + _N), (6, 40)),
    "院必": (re.compile(r"院(?:訂)?必(?:修)?" + _N), (0, 50)),
    "系必": (re.compile(r"系(?:訂)?必(?:修)?" + _N), (10, 90)),
    "系選": (re.compile(r"(?:系選|本系專業選修|專業選修)[^\d\n]{0,10}?(?:最低)?[^\d\n]{0,4}?(\d{1,3})\s*學分"), (0, 70)),
    "選修": (re.compile(r"(?<![系專業])(?:自由選修|總選修|選修學分|選修)" + _N), (0, 80)),
}
TOTAL_PATTERN = re.compile(r"(?:畢業(?:最低)?(?:總)?學分(?:數)?|最低畢業學分)[^\d\n]{0,12}?(\d{2,3})")
GE_TOTAL_PATTERN = re.compile(r"(?:興趣自選|通識)[^\n]{0,30}?(\d{1,2})\s*學分")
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


def find_pdf_url(page_url, year, timeout=8):
    soup = BeautifulSoup(_get(page_url, timeout).text, "lxml")
    pat = re.compile(rf"/{DEPT_CODE}_{DEGREE_CODE}_{year}_(\d{{8}})")
    best = None
    for a in soup.find_all("a", href=True):
        m = pat.search(a["href"])
        if m and a["href"].lower().split("?")[0].endswith(".pdf"):
            if best is None or m.group(1) > best[0]:
                best = (m.group(1), urljoin(page_url, a["href"]))
    return best[1] if best else None


def pdf_text(pdf_bytes):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join((p.extract_text() or "") for p in reader.pages)


def parse_requirements(text):
    """從 PDF 純文字解析總學分欄位。回傳 dict（可能只含部分欄位）。"""
    flat = re.sub(r"[ \t　]+", "", text)
    req, found = {}, []
    for key, (pat, (lo, hi)) in FIELD_PATTERNS.items():
        for m in pat.finditer(flat):
            v = int(m.group(1))
            if lo <= v <= hi:
                req[key] = v
                found.append(key)
                break
    out = {"req": req, "parsed_fields": found}
    m = TOTAL_PATTERN.search(flat)
    if m and 100 <= int(m.group(1)) <= 160:
        out["graduation_total"] = int(m.group(1))
    return out


def fetch_rules(year, timeout=8):
    """抓取並解析指定學年度規則；任何一步失敗回傳 None（例外由呼叫端處理）。"""
    page = find_year_page(year, timeout)
    if not page:
        return None
    pdf = find_pdf_url(page, year, timeout)
    if not pdf:
        return None
    parsed = parse_requirements(pdf_text(_get(pdf, timeout * 3).content))
    core = [k for k in ("校必", "院必", "系必") if k in parsed["parsed_fields"]]
    if len(core) < MIN_FIELDS:
        return None
    parsed.update(year=year, source_url=pdf, verified=True)
    return parsed
