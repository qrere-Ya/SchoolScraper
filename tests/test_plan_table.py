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


def plan_row(plan_code, plan_name, plan_crd, req_type, sem="-", code="", name="", crd="", c_type="", grade="",
             period="1121", first=False, status=""):
    """真實 SD0103 的欄位順序。「類別」欄跨列合併，所以一般列 15 格、整張表第一列 16 格；
    沒修過的列（橘色）只有計畫那幾格加一格「-」。"""
    plan = [period, plan_code, plan_name, plan_crd, req_type]
    if not code and not grade and not status and sem == "-":
        return _row((["歷年成績審核"] if first else []) + [""] + plan + ["-"])
    taken = ["", sem, code, name, crd, c_type, grade, status, ""]
    return _row((["歷年成績審核"] if first else []) + [""] + plan + taken)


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
        plan_row("2811A1", "經濟學", 2, "3-院必", "112-1", "2811A1", "經濟學", 2, "3-院必", "80"),
        plan_row("2811C1", "商事法", 2, "3-院必", "112-2", "2811C1", "商事法", 2, "3-院必", "75"),
        plan_row("2811B1", "微積分", 3, "3-院必", "112-1", "2811B1", "微積分", 3, "7-選修", "70"),
        plan_row("2811D1", "會計學", 2, "3-院必"),
        plan_row("2811E1", "管理學", 3, "3-院必", "113-1", "2811E1", "管理學", 3, "3-院必", "82"),
        plan_row("2821B1", "統計學", 3, "3-院必"),
        plan_row("2841C1", "企業倫理", 2, "3-院必", "114-1", "2841C1", "企業倫理", 2, "3-院必", "88"),
        plan_row("2832F1", "專業英文(一)", 2, "3-院必", "114-2", "2832F1", "專業英文(一)", 2, "3-院必", "90"),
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
        plan_row("2811A1", "經濟學", 2, "3-院必", "111-2", "2811A1", "經濟學", 2, "3-院必", "40"),   # 不及格的舊紀錄
        plan_row("2811A1", "經濟學", 2, "3-院必", "113-1", "2811A1", "經濟學", 2, "3-院必", "85"),   # 重修也及格
        plan_row("2811E1", "管理學", 3, "3-院必", "113-1", "2811E1", "管理學", 3, "3-院必", "82"),   # 完全重複的列
    ]
    assert run(rows, CURR)["done"]["院必"] == 14


def test_plan_credit_is_used_when_transcript_credit_is_missing():
    rows = [plan_row("2811B1", "微積分", 3, "3-院必", "112-1", "2811B1", "微積分", "", "抵免", "抵免")]
    assert run(rows)["done"]["院必"] == 3


def test_not_taken_or_failed_plan_courses_are_not_counted():
    rows = [plan_row("2811D1", "會計學", 2, "3-院必"),                                               # 沒修過（橘色列）
            plan_row("2811F1", "作業研究", 3, "4-系必", "113-1", "2811F1", "作業研究", 3, "4-系必", "45")]  # 不及格
    d = run(rows)
    assert d["done"]["院必"] == 0 and d["done"]["系必"] == 0


def test_dept_and_school_required_use_plan_type_too():
    rows = [plan_row("2811M1", "程式設計", 2, "4-系必", "112-1", "2811M1", "程式設計", 2, "4-系必", "90"),
            plan_row("U1001", "國文(一)", 2, "2-校必", "112-1", "U1001", "國文(一)", 2, "2-校必", "86"),
            plan_row("2811Y1", "計算機概論", 2, "4-系必", "112-2", "2811Y1", "計算機概論", 2, "7-選修", "77")]
    d = run(rows)
    assert d["done"]["系必"] == 4 and d["done"]["校必"] == 2 and d["done"]["選修"] == 0


def test_duplicate_rows_in_current_schedule_count_once():
    cur = [("選修", "ITM41T", "數位創新產業應用", 2), ("選修", "ITM41T", "數位創新產業應用", 2),
           ("選修", "ITM41K", "類神經網路實務與應用", 3)]
    d = run([], cur)
    assert d["curr"]["選修"] == 5 and d["curr"]["系選"] == 5


def test_many_courses_with_the_same_credit_do_not_collapse_into_one():
    """回歸：舊寫法用「從左數第 4 格」當課名，在合併列上會抓到學分數字，所有 2 學分的課被當成同一門。"""
    rows = [plan_row(f"28{i}", f"課{i}", 2, "3-院必", "112-1", f"28{i}", f"課{i}", 2, "3-院必", "80") for i in range(5)]
    assert run(rows)["done"]["院必"] == 10


def test_same_course_repeated_in_program_sections_is_not_double_counted():
    """同一門課又出現在深化學程／微學程區塊（應修選別是「必修」、已修選別仍是 3-院必）：只算一次。"""
    rows = college_rows() + [
        plan_row("2811B1", "微積分", 3, "必修", "112-1", "2811B1", "微積分", 3, "3-院必", "70", period="1131"),
        plan_row("2811E1", "管理學", 3, "必修", "113-1", "2811E1", "管理學", 3, "3-院必", "82", period="1131"),
    ]
    assert run(rows, CURR)["done"]["院必"] == 14


def test_not_taken_rows_are_short_and_ignored():
    d = run([plan_row("2842D1", "專業英文(二)", 2, "3-院必", period="1151"),
             plan_row("964001", "英外語文畢業能力指標", 0, "2-校必", period="1151", first=True)])
    assert d["done"]["院必"] == 0 and d["done"]["校必"] == 0


def test_first_row_with_extra_category_cell_is_read_the_same():
    rows = [plan_row("2811A1", "經濟學", 2, "3-院必", "112-1", "2811A1", "經濟學", 2, "3-院必", "80", first=True)]
    assert run(rows)["done"]["院必"] == 2


def test_transfer_credit_rows_have_no_grade_but_status_is_credited():
    """回歸（轉學生）：抵免的課成績欄空白，「抵免」寫在狀態欄，仍要算進已修學分。"""
    rows = [
        plan_row("2811A1", "經濟學", 2, "3-院必", "114-1", "2811A1", "28-經濟學", 2, "3-院必", "78"),
        plan_row("2811C1", "商事法", 2, "3-院必", "114-1", "2811C1", "28-商事法", 2, "3-院必", "84"),
        plan_row("2811B1", "微積分", 3, "3-院必", "112-1", "2811B1", "微積分", 3, "3-院必", "", status="抵免"),
        plan_row("2811D1", "會計學", 2, "3-院必"),   # 還沒修
        plan_row("2811E1", "管理學", 3, "3-院必", "114-2", "2811E1", "28-管理學", 3, "3-院必", "82"),
        plan_row("2841C1", "企業倫理", 2, "3-院必", "114-1", "2841C1", "28-企業倫理", 2, "3-院必", "81"),
        plan_row("2832F1", "專業英文(一)", 2, "3-院必", "114-2", "2832F1", "28-專業英文(一)", 2, "3-院必", "87"),
    ]
    assert run(rows)["done"]["院必"] == 14


def test_credited_school_required_rows_without_plan_code():
    """體育、大學英文、國文等列：計畫課碼是空的、成績空白、狀態抵免。"""
    rows = [plan_row("", "", 2, "2-校必", "112-1", "9912D1", "大學體育(1)", 2, "2-校必", "", status="抵免", first=True),
            plan_row("", "", 2, "2-校必", "112-1", "961071", "大學英文(1)", 2, "2-校必", "", status="抵免", period="1121"),
            plan_row("971011", "國文(1)", 2, "2-校必", "112-1", "971011", "國文(1)", 2, "2-校必", "", status="抵免")]
    assert run(rows)["done"]["校必"] == 6


def test_no_grade_and_no_credit_status_is_not_counted():
    rows = [plan_row("2811B1", "微積分", 3, "3-院必", "112-1", "2811B1", "微積分", 3, "3-院必", "")]
    assert run(rows)["done"]["院必"] == 0
