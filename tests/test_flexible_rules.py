import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import rules, regcurr
from src.core.demo_data import build_demo, build_pages
from src.core.scraper import analyze_html, evaluate


def test_cohort_from_student_id():
    assert rules.cohort_from_student_id("11212345") == 112
    assert rules.cohort_from_student_id("abc") is None
    assert rules.cohort_from_student_id("99912345") is None


def test_available_years_cover_new_cohorts():
    import datetime
    assert rules.available_years(datetime.date(2026, 12, 1))[0] == 115
    assert rules.available_years(datetime.date(2027, 9, 1))[0] == 116  # 明年自動多一屆
    assert rules.available_years()[-1] == 106


def test_semester_math():
    assert rules.date_semester(__import__("datetime").date(2026, 12, 16)) == (115, 1)
    assert rules.date_semester(__import__("datetime").date(2027, 3, 1)) == (115, 2)
    assert rules.date_semester(__import__("datetime").date(2027, 1, 10)) == (115, 1)
    assert rules.sem_add((114, 2), 1) == (115, 1)
    assert rules.sem_add((115, 1), -1) == (114, 2)
    assert rules.remaining_semesters((114, 2), 112) == [(115, 1), (115, 2)]
    assert rules.remaining_semesters((116, 1), 112) == []  # 延修：已超過標準年限


def test_rules_resolution_and_fallback():
    r112, m112 = rules.resolve_rules(112, allow_network=False)
    assert r112["req"]["系選"] == 15 and m112["verified"]
    r114, _ = rules.resolve_rules(114, allow_network=False)
    assert r114["req"]["系選"] == 22
    # 沒有種子的學年（例如尚未公布的 116）借用最接近的 115，並警告請核對
    r116, m116 = rules.resolve_rules(116, allow_network=False)
    assert m116["source"] == "nearest" and "請核對" in m116["warning"] and not m116["verified"]
    assert r116["req"]["系必"] == 44


def test_parse_requirements_from_text():
    text = "校訂必修 18 學分\n院訂必修21學分\n系訂必修 41 學分\n本系專業選修最低22學分\n選修 38 學分\n畢業最低學分 128"
    out = regcurr.parse_requirements(text)
    assert out["req"] == {"校必": 18, "院必": 21, "系必": 41, "系選": 22, "選修": 38}
    assert out["graduation_total"] == 128


def test_parse_rejects_out_of_range():
    out = regcurr.parse_requirements("校訂必修 3 學分\n院訂必修 21 學分")
    assert "校必" not in out["req"]


def test_find_pdf_picks_latest_date(monkeypatch):
    html = ('<a href="/var/file/59/1059/img/474/280_A_114_20250101.pdf">x</a>'
            '<a href="/var/file/59/1059/img/474/280_A_114_20260714.pdf">y</a>'
            '<a href="/var/file/59/1059/img/474/280_A_115_20261201.pdf">z</a>'
            '<a href="/var/file/59/1059/img/474/210_A_114_20270101.pdf">w</a>')

    class R:
        text = html
        def raise_for_status(self): pass
    monkeypatch.setattr(regcurr, "_get", lambda url, timeout: R())
    assert regcurr.find_pdf_url("https://regcurr.usc.edu.tw/p/x", 114).endswith("280_A_114_20260714.pdf")


def test_demo_analysis_and_dynamic_labels():
    d = build_demo(112)
    assert d["labels"]["curr"] == "修習中(115-1)"
    assert d["labels"]["futu"] == "尚待修習(115-2)"
    assert d["req"]["系選"] == 15
    assert d["failed_courses"] and d["missing_courses"] and d["other_courses"]
    assert d["ge_notes"]["missing_must"] == []  # 官方計畫表沒有規定必修的通識領域
    assert d["futu"]["通識_未分類"] >= 2


def test_requirements_follow_cohort():
    assert build_demo(112)["req"]["系選"] == 15
    assert build_demo(114)["req"]["系選"] == 22
    assert build_demo(116)["rules_meta"]["warning"]


def test_evaluation_boundaries():
    cap = {"per_semester": 22.5, "summer": 9}
    two = [(115, 1), (115, 2)]
    assert evaluate(0, False, two, (115, 2), cap)["code"] == "done"
    assert evaluate(45, True, two, (115, 2), cap)["code"] == "ok"
    assert evaluate(54, True, two, (115, 2), cap)["code"] == "summer"
    assert evaluate(55, True, two, (115, 2), cap)["code"] == "delay"
    # 降轉／延修：已無剩餘學期，只剩暑修額度
    assert evaluate(9, True, [], (115, 2), cap)["code"] == "summer"
    assert evaluate(10, True, [], (115, 2), cap)["code"] == "delay"


def test_extended_student_uses_later_semester():
    """成績單已出現比日期更晚的學期（例如延修生），目前學期應往後推。"""
    sd, sc = build_pages(110)  # 110 入學，成績到 113-x；今天是 115-1
    r, m = rules.resolve_rules(110, allow_network=False)
    d = analyze_html(sd, sc, rules=r, rules_meta=m)  # 不指定 current_sem
    assert d["summary"]["current_sem"] == "115-1"
    assert d["summary"]["remaining_sems"] == []  # 110 入學最後一學期是 113-2 → 已延修
