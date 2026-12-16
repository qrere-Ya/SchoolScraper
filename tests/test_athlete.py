"""運動績優生（體保生）：通識只需運動專項訓練 8 學分、不套用領域數；體育必修免修。
依據：112 學年計畫表備註第 7 條＋註課組回覆（運動專項訓練 8 學分即可；體育興趣選項不需修）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_plan_table import plan_row as P, sd_page, sc_page
from src.core import rules
from src.core.scraper import analyze_html


def rows(train_credits=(2, 2, 2, 2), with_train=True):
    r = [P("", "大學體育(1)", 2, "2-校必", "112-1", "9912D1", "大學體育(1)", 2, "2-校必", "80", first=True),
         # 尚未修的體育列：真實頁面是整列空白（15 格），不是短列
         P("", "體育興趣選項", 2, "2-校必", sem="", period="1152")]
    if with_train:
        for i, c in enumerate(train_credits, 1):
            r.append(P("", "", "", "", f"11{3 + i // 3}-{1 + i % 2}", f"SPT{i}", f"運動代表隊-運動專項訓練({i})", c, "9-通識", "85", period=""))
    return r


def run(sd_rows, sc=(), athlete=None):
    r, m = rules.resolve_rules(112, allow_network=False)
    return analyze_html(sd_page(sd_rows), sc_page(list(sc)), rules=r, rules_meta=m, current_sem=(115, 1), athlete=athlete)


def test_auto_detected_athlete_ge_only_needs_8_training_credits():
    d = run(rows())
    a = d["athlete"]
    assert a["enabled"] and a["detected"] and not a["manual"]
    assert (a["train_done"], a["train_curr"]) == (8, 0)
    assert d["req"]["通識_未分類"] == 8 and d["futu"]["通識_未分類"] == 0


def test_athlete_pe_pending_row_exempt():
    d = run(rows())
    assert d["athlete"]["pe_exempt_credits"] == 2
    assert d["req"]["校必"] == 16                      # 18 − 免修的體育興趣選項 2
    assert all("體育" not in n for n, _ in d["missing_courses"])
    assert d["done"]["校必"] == 2                      # 已修的體育(1) 仍算已完成


def test_non_athlete_same_page_is_unchanged():
    d = run(rows(), athlete=False)
    assert not d["athlete"]["enabled"]
    assert d["req"]["校必"] == 18
    assert any("體育" in n for n, _ in d["missing_courses"])
    assert d["req"]["通識_未分類"] == 10 and d["futu"]["通識_未分類"] > 0   # 一般生仍須 4 領域


def test_partial_training_counts_current_term():
    d = run(rows(train_credits=(2, 2)), sc=[("通識", "SPT3", "運動代表隊-運動專項訓練(3)", 2)])
    a = d["athlete"]
    assert (a["train_done"], a["train_curr"]) == (4, 2)
    assert d["futu"]["通識_未分類"] == 2               # 8 − 4 − 2


def test_no_training_courses_means_regular_student():
    d = run(rows(with_train=False))
    assert not d["athlete"]["enabled"] and not d["athlete"]["detected"]
    assert d["req"]["校必"] == 18


def test_manual_athlete_without_courses_needs_full_8():
    d = run(rows(with_train=False), athlete=True)
    assert d["athlete"]["enabled"] and d["futu"]["通識_未分類"] == 8


def test_other_ge_credits_still_count_toward_total_credits():
    base = rows()
    base.append(P("", "", "", "", "114-1", "GE1", "公民社會課", 2, "9-通識", "88", period=""))
    d = run(base)
    assert d["futu"]["通識_未分類"] == 0
    assert sum(v for k, v in d["done"].items() if k.startswith("通識_")) == 10   # 超修仍列入畢業學分


def test_course_lists_explain_the_training_count():
    """課名不是「運動專項訓練」的運動與健康促進課程不計入 8 學分，但要列出來讓使用者看得出差在哪。"""
    r = rows(train_credits=(2, 2, 2))
    r.append(P("", "", "", "", "114-2", "HP9", "羽球", 2, "9-通識", "88", period=""))
    d = run(r)
    a = d["athlete"]
    assert a["train_done"] == 6 and len(a["train_courses"]) == 3
    assert d["futu"]["通識_未分類"] == 2


def test_exempt_courses_listed_not_hidden():
    d = run(rows())
    assert d["exempt_courses"] == [{"name": "體育興趣選項", "type": "校必", "credit": 2}]
    assert run(rows(), athlete=False)["exempt_courses"] == []


def test_current_term_courses_listed_with_bucket():
    sc = [("必", "2841A1", "專題（二）", 2), ("校", "LANG-400", "英外語文畢業能力指標", 0),
          ("院", "2842D1", "專業英文(二)", 2), ("選", "ITM-41M-01", "資訊管理實習(一)", 3)]
    d = run(rows(with_train=False), sc=sc, athlete=False)
    got = {c["name"]: (c["credit"], c["bucket"]) for c in d["curr_courses"]}
    assert got["專題（二）"] == (2, "系必") and got["英外語文畢業能力指標"] == (0, "校必")
    assert got["專業英文(二)"] == (2, "院必") and got["資訊管理實習(一)"] == (3, "系選")
    assert d["curr"]["校必"] == 0 and d["curr"]["院必"] == 2
