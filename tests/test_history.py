"""SD0101 歷年成績查詢：計畫表（SD0103）看不到的不及格／停修／缺曠要從這頁補。
資料取自一位運動績優生的實際畫面（112–114 學年）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.core.scraper import (parse_history, summarize_failures, failure_line, grade_status,
                              analyze_html, classify_login_failure)
from src.core import rules
from test_plan_table import plan_row as P, sd_page, sc_page


def hist_page(blocks):
    """blocks: [(學年, [(選別, 科目, 上學分, 上成績, 下學分, 下成績), ...])]；版型同真實頁面。"""
    out = ["<table>"]
    for y, courses in blocks:
        out.append(f"<tr><th colspan=2>{y}學年</th><th colspan=2>上學期</th><th colspan=2>下學期(含暑修;但不計入當學期學分數)</th></tr>")
        out.append("<tr><th>選別</th><th>科目</th><th>學分</th><th>成績</th><th>學分</th><th>成績</th></tr>")
        for c in courses:
            out.append("<tr>" + "".join(f"<td>{x}</td>" for x in c) + "</tr>")
        out.append("<tr><td colspan=2>學業成績總平均：</td><td colspan=2>77.21</td><td colspan=2>76.17</td></tr>")
    out.append("</table>")
    return "".join(out)


BLOCKS = [
    (112, [("必", "大學體育(1)籃球代表隊", "2", "95", "-", "---"),
           ("必", "大學體育(2)籃球代表隊", "-", "---", "2", "50"),
           ("必", "經濟學", "-", "---", "2", "42"),
           ("必", "管理學", "-", "---", "3", "60")]),
    (113, [("通", "大學體育-運動專項訓練(1)籃球代表隊", "2", "95", "-", "---"),
           ("通", "大學體育-運動專項訓練(2)籃球代表隊", "-", "---", "2", "95")]),
    (114, [("必", "經濟學", "2", "74", "-", "---"),
           ("選", "大數據行銷初探", "1", "0 缺曠時數達1/3", "-", "---"),
           ("通", "大學體育-運動專項訓練(3)籃球代表隊", "2", "80", "-", "---"),
           ("通", "大學體育-運動專項訓練(4)籃球代表隊", "-", "---", "2", "50")]),
]


def test_grade_status():
    assert grade_status("60") == "pass" and grade_status("59") == "fail"
    assert grade_status("0 缺曠時數達1/3") == "fail"
    assert grade_status("---") is None and grade_status("") is None
    assert grade_status("抵免") == "pass" and grade_status("停修") == "fail"


def test_parse_history_reads_both_terms_and_skips_blanks():
    recs = parse_history(hist_page(BLOCKS))
    assert len(recs) == 10
    assert {"sem": "112-2", "name": "經濟學", "type": "必", "credit": 2, "grade": "42", "status": "fail"} in recs
    assert all(r["grade"] not in ("---", "-") for r in recs)


def test_failures_marked_resolved_or_not():
    fails = summarize_failures(parse_history(hist_page(BLOCKS)))
    by = {d["name"]: d for d in fails}
    assert by["經濟學"]["resolved"] and by["經濟學"]["resolved_sem"] == "114-1"      # 重修 74 分通過
    assert not by["大學體育(2)籃球代表隊"]["resolved"]
    assert not by["大學體育-運動專項訓練(4)籃球代表隊"]["resolved"]
    assert not by["大數據行銷初探"]["resolved"]
    assert [d["resolved"] for d in fails] == sorted(d["resolved"] for d in fails)    # 未解決的排前面
    assert "尚未重修及格" in failure_line(by["大學體育-運動專項訓練(4)籃球代表隊"])
    assert "重修通過" in failure_line(by["經濟學"])


def test_in_progress_retake_counts_as_not_unresolved():
    fails = summarize_failures(parse_history(hist_page(BLOCKS)), current_names=["大數據行銷初探"])
    d = next(x for x in fails if x["name"] == "大數據行銷初探")
    assert d["in_progress"] and "重修中" in failure_line(d)


def analyze(blocks):
    r, m = rules.resolve_rules(112, allow_network=False)
    sd = [P("", "大學體育(1)", 2, "2-校必", "112-1", "9912D1", "大學體育(1)籃球代表隊", 2, "2-校必", "95", first=True),
          P("", "體育興趣選項", 2, "2-校必", sem="", period="1152")]
    for i, (sem, g) in enumerate([("113-1", "95"), ("113-2", "95"), ("114-1", "80")], 1):
        sd.append(P("", "", "", "", sem, f"SPT{i}", f"大學體育-運動專項訓練({i})籃球代表隊", 2, "9-通識", g, period=""))
    return analyze_html(sd_page(sd), sc_page([]), rules=r, rules_meta=m, current_sem=(115, 1),
                        html_hist=hist_page(blocks))


def test_analyze_replaces_empty_failure_list_with_history():
    d = analyze(BLOCKS)
    assert d["history_source"] == "SD0101"
    assert len(d["failed_courses"]) == 4 and d["failed_courses"][0].startswith("⚠️")


def test_athlete_banner_data_flags_failed_training_and_pe():
    a = analyze(BLOCKS)["athlete"]
    assert a["train_done"] == 6
    assert any("運動專項訓練(4)" in x for x in a["train_failed"])
    assert any("大學體育(2)" in x for x in a["pe_failed"])


def test_without_history_falls_back_to_sd0103():
    r, m = rules.resolve_rules(112, allow_network=False)
    d = analyze_html(sd_page([]), sc_page([]), rules=r, rules_meta=m, current_sem=(115, 1))
    assert d["history_source"] == "SD0103" and d["failed_detail"] == []


def test_login_page_vs_logged_in_home():
    home = "<div>教務行政資訊系統 Link 目前使用者： 葉君緯 Toggle navigation SB0101-新生學籍資料填報</div>"
    assert classify_login_failure(home) == "logged_in"
    assert classify_login_failure("<label>驗證碼 Verification code</label>目前使用者") != "logged_in"
