"""全系規則：系所代碼、學號解析、每系每屆種子、抬頭校正、組別必修。"""
import asyncio
import glob
import json
import os

import pytest

from src.core import depts, regcurr, rules, scraper


def test_student_id_parts():
    assert rules.cohort_from_student_id("A112280042") == 112
    assert rules.cohort_from_student_id("11212345") == 112          # 舊測試用格式維持相容
    assert depts.dept_from_student_id("A112280042") == "280"
    assert depts.dept_from_student_id("A114230007") == "230"
    assert depts.dept_from_student_id("abc") is None
    assert depts.dept_from_student_id("A112999001") is None        # 不認得的系所碼不亂猜
    assert depts.dept_from_student_id("A112050001") is None        # 音樂系只到「系」，組別要自己選
    assert depts.group_choices("A112050001")[1] == ["051", "052", "054", "055"]
    assert depts.group_choices("A112140009")[1] == ["141", "144"]
    assert depts.group_choices("A112280042") is None


def test_dept_name_lookup():
    assert depts.code_from_name("資訊科技與管理學系四年乙班") == "280"
    assert depts.code_from_name("企業管理學系三年甲班") == "230"
    assert depts.code_from_name("音樂學系四年甲班") is None          # 有組別，無法只靠名稱判斷
    assert depts.dept_prefixes("280") == ["28", "ITM"]
    assert depts.dept_prefixes("230") == ["23"]


def test_every_seed_is_consistent():
    """每份種子：檔名的學年／系所代碼與內容一致，且各項學分加總＝畢業總學分（verified 的才檢查）。"""
    files = glob.glob(os.path.join(rules.RULES_DIR, "seed", "*.json"))
    assert len(files) >= 90
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        name = os.path.basename(f)[:-5]
        year, _, code = name.partition("_")
        assert d["year"] == int(year), name
        assert (d.get("dept_code") or depts.DEFAULT_DEPT) == (code or depts.DEFAULT_DEPT), name
        if d.get("dept_code") and d.get("verified"):
            r = d["req"]
            ge = 0 if d.get("school_required_includes_ge") else d["ge"]["total"]
            assert r["校必"] + r["院必"] + r["系必"] + r["選修"] + ge == d["graduation_total"], name


def test_all_current_cohorts_have_every_dept():
    for y in (112, 113, 114, 115):
        for code in depts.DEPTS:
            r, m = rules.resolve_rules(y, allow_network=False, dept=code)
            assert m["source"] in ("seed", "manual") and m["verified"] and not m["warning"], (y, code, m)
            assert r["dept_code"] == code and depts.name_of(code) in r["dept"]


def test_dept_specific_numbers():
    r, m = rules.resolve_rules(112, allow_network=False, dept="230")      # 企管
    assert (r["req"]["院必"], r["req"]["系必"], r["req"]["系選"]) == (33, 30, 23)
    assert r["dept_course_prefixes"] == ["23"] and r["graduation_total"] == 128
    r, _ = rules.resolve_rules(112, allow_network=False, dept="120")      # 建築：150 學分
    assert r["graduation_total"] == 150
    r, _ = rules.resolve_rules(113, allow_network=False, dept="141")      # 媒傳：學籍分組必修 14 併入系必 → 44
    assert r["req"]["系必"] == 44
    r, _ = rules.resolve_rules(112, allow_network=False, dept="060")      # 法律：沒有院必
    assert r["req"]["院必"] == 0


def test_itm_rules_unchanged():
    r, m = rules.resolve_rules(112, allow_network=False)
    assert r["req"] == {"校必": 18, "院必": 21, "系必": 41, "選修": 38, "系選": 15}
    assert m["dept"] == "280" and r["dept_course_prefixes"] == ["28", "ITM"]


def test_missing_dept_rules_warn_loudly():
    r, m = rules.resolve_rules(112, allow_network=False, dept="999")
    assert "不認得" in m["warning"]
    r, m = rules.resolve_rules(116, allow_network=False, dept="230")      # 沒有 116 → 借用最近一屆並警告
    assert m["source"] == "nearest" and "115" in m["warning"] and not m["verified"]
    r, m = rules.resolve_rules(106, allow_network=False, dept="020")      # 餐飲系沒有 106 以前的種子
    assert m["source"] in ("nearest",)


def test_find_pdf_url_by_dept():
    html = ('<a href="/var/file/59/1059/img/474/230_A_112_20250101.pdf">學士班</a>'
            '<a href="/var/file/59/1059/img/474/230_A_112_20251223.pdf">學士班</a>'
            '<a href="/var/file/59/1059/img/474/280_A_112_20241217.pdf">學士班</a>'
            '<a href="/var/file/59/1059/img/474/230_N_112_20230523.pdf">進修</a>')
    base = "https://regcurr.usc.edu.tw/p/x"
    assert regcurr.find_pdf_url(base, 112, html=html, dept="230").endswith("230_A_112_20251223.pdf")
    assert regcurr.find_pdf_url(base, 112, html=html).endswith("280_A_112_20241217.pdf")
    assert regcurr.find_pdf_url(base, 112, html=html, dept="270") is None   # 其他學系不套用資管系的舊版寫法


GROUP_TEXT = ("學分數規範(1)畢業總學分最低：128學分(2)校訂必修：18學分,興趣自選最低：10學分(3)院訂必修：14學分"
              "(4)系訂必修：30學分(5)學籍分組必修：14學分(6)選修學分數：42學分(本系專業選修最低：26學分)實習學分說明")


def test_group_required_folds_into_dept_required():
    p = regcurr.parse_requirements(GROUP_TEXT, "媒體傳達設計學系")
    assert p["req"]["系必"] == 44 and p["group_required"] == 14
    assert p["sum_check"]["ok"] and p["sum_check"]["sum"] == 128


def test_sum_check_flags_wrong_parse():
    bad = GROUP_TEXT.replace("系訂必修：30學分", "系訂必修：31學分").replace("(5)學籍分組必修：14學分", "")
    p = regcurr.parse_requirements(bad, "媒體傳達設計學系")
    assert p["sum_check"]["ok"] is False
    out = regcurr.finalize(p, 113, "141", "http://x/141_A_113.pdf")
    assert out["verified"] is False and "對不上" in out["check_note"]


def test_student_header_and_thresholds():
    html = ('<html><body><div>A28042 資訊科技與管理學系四年乙班 A112280042 葉某某 學習計畫適用學年度:112 '
            '《成績與課程計畫對照》</div></body></html>')
    h = scraper.parse_student_header(html)
    assert h == {"class_label": "資訊科技與管理學系四年乙班", "plan_year": 112, "dept_code": "280"}
    assert "葉" not in json.dumps(h, ensure_ascii=False)               # 姓名不往下傳
    assert scraper.parse_student_header("<html></html>") == {"class_label": "", "plan_year": None, "dept_code": None}


def test_group_required_course_counts_as_dept_required():
    d = scraper.get_empty_summary()
    scraper.categorize_credit(d, "組必", 2, "", "1411A1")
    assert d["系必"] == 2


def test_analyze_uses_dept_rules_and_notes():
    from src.core.demo_data import build_pages
    sd, sc = build_pages(112)
    r, m = rules.resolve_rules(112, allow_network=False, dept="230")
    out = scraper.analyze_html(sd, sc, rules=r, current_sem=(115, 1), rules_meta=m)
    assert out["rules_meta"]["dept_code"] == "230" and "23" in out["rules_meta"]["dept_note"]
    assert out["req"]["院必"] == 33
    r, m = rules.resolve_rules(112, allow_network=False)
    out = scraper.analyze_html(sd, sc, rules=r, current_sem=(115, 1), rules_meta=m)
    assert out["rules_meta"]["dept_note"] == ""                          # 資管系已用真實資料驗證，不加註


def test_run_audit_asks_for_group_before_opening_browser():
    with pytest.raises(scraper.NeedDept) as e:
        asyncio.run(scraper.run_audit("A112050001", "x", False, True))
    assert "組別" in str(e.value)
