"""校必／院必／系必的已修學分以學校修課規劃表的計畫選別（3-院必 等）為準，同一門課只算一次。

情境取自一位 112 學年度入學同學的實際畫面（院必已修應為 14，工具曾算成 11、尚待修習算成 3）。
表格欄位：規劃課碼、規劃課名、規劃學分、計畫選別 … 學期、課碼、課名、學分、選別、成績。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import rules
from src.core.scraper import analyze_html


def _row(cells):
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def plan_row(plan_code, plan_name, plan_crd, req_type, sem="-", code="", name="", crd="", c_type="", grade=""):
    # 16 欄：cols[4]=規劃課名、[5]=規劃學分、[6]=計畫選別、[-8]=學期、[-7]=課碼、[-6]=課名、[-5]=學分、[-4]=選別、[-3]=成績
    return _row(["", "", "", plan_code, plan_name, plan_crd, req_type, "", sem, code, name, crd, c_type, grade, "", ""])


def sd_page(rows):
    return ('<table id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1"><tr><th>h</th></tr>'
            + "".join(rows) + "</table>")


def sc_page(courses):
    rows = [_row(["", t, code, name, "", crd, "", "", "", "", "", ""]) for t, code, name, crd in courses]
    return '<table id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1"><tr><th>h</th></tr>' + "".join(rows) + "</table>"


def run(sd_rows, sc_courses=()):
    r, m = rules.resolve_rules(112, allow_network=False)
    return analyze_html(sd_page(sd_rows), sc_page(sc_courses), rules=r, rules_meta=m, current_sem=(115, 1))


def college_rows():
    """院必 9 門：已修 6 門（14 學分）、本學期 3 門（7 學分）。微積分在成績單的選別是「選修」。"""
    return [
        plan_row("2811A1", "經濟學", 2, "3-院必", "112-1", "2811A1", "經濟學", 2, "院必", "80"),
        plan_row("2811C1", "商事法", 2, "3-院必", "112-2", "2811C1", "商事法", 2, "院必", "75"),
        plan_row("2811B1", "微積分", 3, "3-院必", "112-1", "2811B1", "微積分", 3, "選修", "70"),
        plan_row("2811D1", "會計學", 2, "3-院必"),
        plan_row("2811E1", "管理學", 3, "3-院必", "113-1", "2811E1", "管理學", 3, "院必", "82"),
        plan_row("2821B1", "統計學", 3, "3-院必"),
        plan_row("2841C1", "企業倫理", 2, "3-院必", "114-1", "2841C1", "企業倫理", 2, "院必", "88"),
        plan_row("2832F1", "專業英文(一)", 2, "3-院必", "114-2", "2832F1", "專業英文(一)", 2, "院必", "90"),
        plan_row("2842D1", "專業英文(二)", 2, "3-院必"),
    ]


CURR = [("院必", "2811D1", "會計學", 2), ("院必", "2821B1", "統計學", 3), ("院必", "2842D1", "專業英文(二)", 2)]


def test_college_required_counts_by_plan_type_not_course_type():
    d = run(college_rows(), CURR)
    assert d["done"]["院必"] == 14          # 微積分 3 學分的選別是「選修」，仍要算進院必
    assert d["curr"]["院必"] == 7
    assert d["futu"]["院必"] == 0           # 21 − 14 − 7
    assert d["done"]["選修"] == 0 and d["done"]["系選"] == 0   # 不能再把微積分算成系選（課碼 28 開頭）


def test_repeated_plan_course_is_counted_once():
    rows = college_rows() + [
        plan_row("2811A1", "經濟學", 2, "3-院必", "111-2", "2811A1", "經濟學", 2, "院必", "40"),   # 不及格的舊紀錄
        plan_row("2811A1", "經濟學", 2, "3-院必", "113-1", "2811A1", "經濟學", 2, "院必", "85"),   # 重修也及格
        plan_row("2811E1", "管理學", 3, "3-院必", "113-1", "2811E1", "管理學", 3, "院必", "82"),   # 完全重複的列
    ]
    assert run(rows, CURR)["done"]["院必"] == 14


def test_plan_credit_is_used_when_transcript_credit_is_missing():
    rows = [plan_row("2811B1", "微積分", 3, "3-院必", "112-1", "2811B1", "微積分", "", "抵免", "抵免")]
    assert run(rows)["done"]["院必"] == 3


def test_not_taken_or_failed_plan_courses_are_not_counted():
    rows = [plan_row("2811D1", "會計學", 2, "3-院必"),                                               # 沒修過（橘色列）
            plan_row("2811F1", "作業研究", 3, "4-系必", "113-1", "2811F1", "作業研究", 3, "系必", "45")]  # 不及格
    d = run(rows)
    assert d["done"]["院必"] == 0 and d["done"]["系必"] == 0


def test_dept_and_school_required_use_plan_type_too():
    rows = [plan_row("2811M1", "程式設計", 2, "4-系必", "112-1", "2811M1", "程式設計", 2, "系必", "90"),
            plan_row("U1001", "國文(一)", 2, "2-校必", "112-1", "U1001", "國文(一)", 2, "校必", "86"),
            plan_row("2811Y1", "計算機概論", 2, "4-系必", "112-2", "2811Y1", "計算機概論", 2, "選修", "77")]
    d = run(rows)
    assert d["done"]["系必"] == 4 and d["done"]["校必"] == 2 and d["done"]["選修"] == 0


def test_duplicate_rows_in_current_schedule_count_once():
    cur = [("選修", "ITM41T", "數位創新產業應用", 2), ("選修", "ITM41T", "數位創新產業應用", 2),
           ("選修", "ITM41K", "類神經網路實務與應用", 3)]
    d = run([], cur)
    assert d["curr"]["選修"] == 5 and d["curr"]["系選"] == 5
