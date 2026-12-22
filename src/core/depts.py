"""日間學士班學系對照：系所代碼 ↔ 名稱。

代碼取自課程計畫網站 PDF 檔名（例如 280_A_112_20241217.pdf 的 280），也是學號第 5–7 碼
（A112280042 → 入學 112、系所 280、流水號 042）。音樂、媒體傳達設計兩系依「組別」各有各的計畫表，
學號只認得到系（050、140），組別要使用者自己選。
"""
import re

DEFAULT_DEPT = "280"   # 資訊科技與管理學系（最早支援的學系，檔名維持舊格式）

# 代碼 → (學院, 學系名稱)；有組別的系用組別代碼各自一筆
DEPTS = {
    "010": ("民生學院", "家庭研究與兒童發展學系"),
    "020": ("民生學院", "餐飲管理學系"),
    "030": ("民生學院", "社會工作學系"),
    "040": ("民生學院", "食品營養與保健生技學系"),
    "051": ("民生學院", "音樂學系弦樂組"),
    "052": ("民生學院", "音樂學系聲樂組"),
    "054": ("民生學院", "音樂學系管樂與擊樂組"),
    "055": ("民生學院", "音樂學系鋼琴組"),
    "060": ("法學院", "法律學系"),
    "110": ("設計學院", "服裝設計學系"),
    "120": ("設計學院", "建築設計學系"),
    "130": ("設計學院", "工業產品設計學系"),
    "141": ("設計學院", "媒體傳達設計學系動畫影像設計組"),
    "144": ("設計學院", "媒體傳達設計學系創意媒體設計組"),
    "210": ("管理學院", "會計學系"),
    "220": ("管理學院", "國際經營與貿易學系"),
    "230": ("管理學院", "企業管理學系"),
    "250": ("管理學院", "財務金融學系"),
    "260": ("管理學院", "風險管理與保險學系"),
    "270": ("管理學院", "應用外語學系"),
    "280": ("管理學院", "資訊科技與管理學系"),
}

# 學號只認得到「系」時，底下有幾個組別
GROUPS = {
    "050": ("音樂學系", ["051", "052", "054", "055"]),
    "140": ("媒體傳達設計學系", ["141", "144"]),
}

# 系所代碼 → 該系課碼常見前綴（判斷「系選」用）。資管沿用 28／ITM；其他系暫以代碼前兩碼推定，尚未用真實資料驗證。
_SPECIAL_PREFIXES = {"280": ["28", "ITM"]}


def name_of(code):
    return DEPTS[code][1] if code in DEPTS else ""


def college_of(code):
    return DEPTS[code][0] if code in DEPTS else ""


def dept_prefixes(code):
    return list(_SPECIAL_PREFIXES.get(code, [code[:2]] if code else ["28", "ITM"]))


def normalize(code):
    """把使用者／學號給的代碼整理成計畫表用的代碼；認不得回傳 None。
    050、140 這種只到「系」的代碼回傳 None，由使用者選組別。"""
    code = (str(code or "")).strip()
    return code if code in DEPTS else None


def dept_from_student_id(student_id):
    """學號 → 系所代碼。只在確定是已收錄學系時回傳，否則 None。"""
    m = re.match(r"^[A-Za-z]?(\d{3})(\d{3})\d+$", (student_id or "").strip())
    return normalize(m.group(2)) if m else None


def group_choices(student_id):
    """學號的系所碼是有組別的系（050、140）時，回傳 (系名, [組別代碼])，否則 None。"""
    m = re.match(r"^[A-Za-z]?(\d{3})(\d{3})\d+$", (student_id or "").strip())
    if m and m.group(2) in GROUPS:
        return GROUPS[m.group(2)]
    return None


def code_from_name(name):
    """SD0103 抬頭「資訊科技與管理學系四年乙班」→ 系所代碼；組別系或認不出來回傳 None。"""
    name = name or ""
    hits = [c for c, (_, n) in DEPTS.items() if n in name]
    if len(hits) == 1:
        return hits[0]
    hits = [c for c, (_, n) in DEPTS.items() if n in name and not any(g in n for g in ("組",))]
    return hits[0] if len(hits) == 1 else None


def all_depts():
    """給下拉選單用：[{code, name, college}]。"""
    return [{"code": c, "name": n, "college": col} for c, (col, n) in DEPTS.items()]
