"""（全系版，資管系的核對工具仍是 tools/build_seeds.py）從課程計畫網站抓取所有日間學士班學系的規則，寫成內建種子 src/rules/seed/{學年}_{系所代碼}.json。

用法：python tools/build_dept_seeds.py 112 113 114 115
資管系（280）的種子已逐屆人工核對，這支工具不會覆寫，只會拿解析結果和現有種子比對，確認解析器沒偏掉。
每份種子的 verified 只在「各項學分加總＝畢業總學分」時為 true；對不上的會附 check_note，畫面會顯示警告。
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from bs4 import BeautifulSoup          # noqa: E402
from urllib.parse import urljoin        # noqa: E402
from src.core import depts, regcurr     # noqa: E402

SEED_DIR = os.path.join(ROOT, "src", "rules", "seed")


def evidence_lines(text):
    block = regcurr._requirement_block(regcurr._flatten(text))
    return re.findall(r"\(\d\)[^()]{3,70}", block)[:8]


def build(year, timeout=30):
    page = regcurr.find_year_page(year, timeout)
    if not page:
        print(f"{year}: 找不到學年度頁面")
        return
    for code in depts.DEPTS:
        pdf = regcurr.find_pdf_url(page, year, timeout, dept=code)
        if not pdf:
            print(f"{year} {code} {depts.name_of(code)}: 頁面上沒有日間學士班 PDF 連結")
            continue
        text = regcurr.pdf_text(regcurr._get(pdf, timeout * 2).content)
        parsed = regcurr.parse_requirements(text, depts.name_of(code))
        core = [k for k in ("校必", "院必", "系必") if k in parsed["parsed_fields"]]
        if parsed["scope"] == "master" or len(core) < regcurr.MIN_FIELDS or "graduation_total" not in parsed:
            print(f"{year} {code} {depts.name_of(code)}: 解析不到足夠欄位，略過")
            continue
        rules = regcurr.finalize(parsed, year, code, pdf)
        seed = {"year": year, "dept_code": code, "dept": depts.name_of(code), "source_url": pdf,
                "verified": rules["verified"], "verified_method": rules["verified_method"],
                "graduation_total": rules["graduation_total"], "req": rules["req"],
                "school_required_includes_ge": rules["school_required_includes_ge"],
                "ge": rules.get("ge", {}), "evidence": evidence_lines(text)}
        if rules.get("group_required"):
            seed["group_required"] = rules["group_required"]
        if rules.get("check_note"):
            seed["check_note"] = rules["check_note"]
        path = os.path.join(SEED_DIR, f"{year}.json" if code == depts.DEFAULT_DEPT else f"{year}_{code}.json")
        if code == depts.DEFAULT_DEPT:
            old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
            same = old.get("req") == seed["req"] and old.get("graduation_total") == seed["graduation_total"]
            print(f"{year} {code} {depts.name_of(code)}: 與現有種子{'一致' if same else '不同！'}（不覆寫）")
            continue
        with open(path, "w", encoding="utf-8") as f:
            json.dump(seed, f, ensure_ascii=False, indent=2)
        print(f"{year} {code} {depts.name_of(code)}: {'✓' if seed['verified'] else '✗ 未通過加總檢查'} {seed['req']}")


if __name__ == "__main__":
    for y in (int(a) for a in sys.argv[1:]) or [112]:
        build(y)
