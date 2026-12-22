"""每屆畢業規則載入與學期計算。

規則來源優先順序（由高到低）：
  1. src/rules/manual/{學年}.json   使用者手動覆蓋（非資管系檔名為 {學年}_{系所代碼}.json，下同）
  2. 實踐大學「入學學生修課計畫表」PDF 即時抓取（成功後寫入 src/rules/cache/）
  3. src/rules/cache/{學年}.json    先前成功抓取的快取
  4. src/rules/seed/{學年}.json     內建種子規則
  5. 最接近的其他學年種子規則（會在畫面警告「未驗證」）
"""
import copy
import datetime
import json
import os
import re
import sys

from src.core import depts
from src.core.depts import DEFAULT_DEPT

RULES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules")
# 打包成單一 EXE 後 RULES_DIR 位在執行時才解壓的暫存資料夾（種子規則唯讀）；
# 手動覆蓋與抓取快取要放在 EXE 旁邊的 rules 資料夾，下次執行才還在、使用者也找得到。
USER_RULES_DIR = (os.path.join(os.path.dirname(sys.executable), "rules")
                  if getattr(sys, "frozen", False) else RULES_DIR)
CACHE_TTL_DAYS = 7
FIRST_YEAR = 106

DEFAULT_RULES = {
    "year": 112,
    "dept": "資訊科技與管理學系",
    "graduation_total": 128,
    "years_to_graduate": 4,
    "req": {"校必": 18, "院必": 21, "系必": 41, "選修": 38, "系選": 15},
    # 106、107 的「校訂必修 28」已含通識（博雅精選 10）；分析引擎看到這個旗標會先扣掉通識學分
    "school_required_includes_ge": False,
    # 官方計畫表並沒有規定必修的通識領域，所以預設不設 must_have
    "ge": {"total": 10, "min_domains": 4, "credits_per_domain": 2, "must_have": []},
    "dept_course_prefixes": ["28", "ITM"],
    # 沿用原程式門檻：兩學期 45 學分、暑修再加 9 學分
    "capacity": {"per_semester": 22.5, "summer": 9},
    "verified": False,
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def cohort_from_student_id(student_id):
    """學號前三碼視為入學學年度（假設）；推不出來回傳 None，由使用者手動選。"""
    m = re.match(r"^[A-Za-z]?(\d{3})", (student_id or "").strip())   # A112280042：開頭可有一個英文字母
    if not m:
        return None
    y = int(m.group(1))
    return y if FIRST_YEAR <= y <= current_roc_year() + 1 else None


def current_roc_year(today=None):
    today = today or datetime.date.today()
    return today.year - 1911


def available_years(today=None):
    """可選的學年度：106 到目前最新學年度。每年自動增加，不必改程式。"""
    newest = current_roc_year(today)
    return list(range(newest, FIRST_YEAR - 1, -1))


def _fname(year, dept):
    """資管系（最早支援的學系）維持舊檔名 {學年}.json，其他學系用 {學年}_{系所代碼}.json。"""
    return f"{year}.json" if dept == DEFAULT_DEPT else f"{year}_{dept}.json"


def _seed_years(dept=DEFAULT_DEPT):
    d = os.path.join(RULES_DIR, "seed")
    pat = r"(\d{3})\.json" if dept == DEFAULT_DEPT else rf"(\d{{3}})_{dept}\.json"
    ys = []
    if os.path.isdir(d):
        for n in os.listdir(d):
            m = re.fullmatch(pat, n)
            if m:
                ys.append(int(m.group(1)))
    return sorted(ys)


def _cache_fresh(data):
    try:
        t = datetime.datetime.fromisoformat(data["fetched_at"])
    except (KeyError, ValueError, TypeError):
        return False
    return (datetime.datetime.now() - t).days < CACHE_TTL_DAYS


def _base_rules(dept):
    """該學系的預設骨架。數字欄位沿用資管系預設值，所以非資管系沒有規則檔時 meta 會明確警告。"""
    base = copy.deepcopy(DEFAULT_RULES)
    base["dept_code"] = dept
    base["dept"] = depts.name_of(dept) or base["dept"]
    base["dept_course_prefixes"] = depts.dept_prefixes(dept)
    return base


def resolve_rules(year, refresh=False, allow_network=True, timeout=8, dept=None):
    """回傳 (rules, meta)。meta 說明規則來源，前端據此顯示警告。dept＝系所代碼，None 視為資管系。"""
    year = int(year) if year else DEFAULT_RULES["year"]
    bad_dept = bool(dept) and depts.normalize(dept) is None
    dept = depts.normalize(dept) or DEFAULT_DEPT
    base = _base_rules(dept)
    meta = {"year": year, "dept": dept, "dept_name": depts.name_of(dept), "source": "default",
            "verified": False, "warning": "", "source_url": ""}
    if bad_dept:
        meta["warning"] = "不認得的系所代碼，改用資訊科技與管理學系規則，請手動選擇學系。"

    manual = _read_json(os.path.join(USER_RULES_DIR, "manual", _fname(year, dept)))
    if manual:
        rules = _merge(base, manual)
        rules["year"] = year
        meta.update(source="manual", verified=True)
        return rules, meta

    cache_path = os.path.join(USER_RULES_DIR, "cache", _fname(year, dept))
    cache = _read_json(cache_path)
    fetched_now = False

    if allow_network and (refresh or not cache or not _cache_fresh(cache)):
        try:
            from src.core import regcurr
            fetched = regcurr.fetch_rules(year, timeout=timeout, dept=dept)
        except Exception as e:  # 網路、解析失敗都退回快取或種子
            fetched = None
            meta["warning"] = f"即時抓取修課計畫表失敗（{type(e).__name__}），改用本機規則。"
        if fetched:
            fetched["fetched_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(fetched, f, ensure_ascii=False, indent=2)
            cache = fetched
            fetched_now = True
            meta["warning"] = ""

    if cache:
        rules = _merge(_merge(base, _nearest_seed(year, dept)[0] or {}), cache)
        rules["year"] = year
        meta.update(source="cache" if not fetched_now else "live",
                    verified=bool(cache.get("verified", False)),
                    source_url=cache.get("source_url", ""))
        missing = [k for k in ("校必", "院必", "系必", "選修", "系選") if k not in cache.get("parsed_fields", [])]
        if missing:
            meta["warning"] = (meta["warning"] + f" 網站未解析出：{'、'.join(missing)}，該項沿用種子值。").strip()
        if cache.get("verified") is False and cache.get("check_note"):
            meta["warning"] = (meta["warning"] + " " + cache["check_note"]).strip()
        return rules, meta

    seed, seed_year = _nearest_seed(year, dept)
    if seed:
        rules = _merge(base, seed)
        rules["year"] = year
        exact = seed_year == year
        meta.update(source="seed" if exact else "nearest", verified=bool(seed.get("verified")) and exact,
                    source_url=seed.get("source_url", "") if exact else "")
        if exact and seed.get("assumed_from"):
            meta["warning"] = (meta["warning"] + f" 網站上沒有 {year} 學年度學士班計畫表，部分欄位暫以 {seed['assumed_from']} 學年度代入，請核對。").strip()
        if not exact:
            meta["warning"] = (meta["warning"] + f" 找不到 {year} 學年規則，暫用 {seed_year} 學年，請核對。").strip()
        elif not meta["verified"]:
            note = seed.get("check_note") or "此屆規則尚未與官方 PDF 核對。"
            meta["warning"] = (meta["warning"] + " " + note).strip()
        return rules, meta

    rules = base
    rules["year"] = year
    if dept == DEFAULT_DEPT:
        meta["warning"] = (meta["warning"] + " 找不到任何規則檔，使用內建預設值，請核對。").strip()
    else:
        rules["rules_missing"] = True
        meta["warning"] = (meta["warning"] + f" 找不到「{depts.name_of(dept)}」{year} 學年度的規則，畫面上的應修學分是借用資管系的數字，"
                           "不可採信；請至課程計畫網站查詢後，用 rules/manual 手動設定。").strip()
    return rules, meta


def _nearest_seed(year, dept=DEFAULT_DEPT):
    ys = _seed_years(dept)
    if not ys:
        return None, None
    best = min(ys, key=lambda y: (abs(y - year), y > year))
    return _read_json(os.path.join(RULES_DIR, "seed", _fname(best, dept))), best


# ---------- 學期計算 ----------

def date_semester(today=None):
    """依日期推算目前學期：8–1 月為上學期，2–7 月為下學期。"""
    today = today or datetime.date.today()
    y = today.year - 1911
    if today.month >= 8:
        return (y, 1)
    if today.month == 1:
        return (y - 1, 1)
    return (y - 1, 2)


def sem_add(sem, n):
    idx = sem[0] * 2 + (sem[1] - 1) + n
    return (idx // 2, idx % 2 + 1)


def sem_str(sem):
    return f"{sem[0]}-{sem[1]}"


def parse_sem(text):
    m = re.search(r"(\d{3})\D?([12])", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def last_semester(cohort, years=4):
    return (cohort + years - 1, 2)


def remaining_semesters(current, cohort, years=4):
    """目前學期之後、到標準修業年限最後一學期為止的學期清單。"""
    last = last_semester(cohort, years)
    out, s = [], sem_add(current, 1)
    while s <= last:
        out.append(s)
        s = sem_add(s, 1)
    return out
