"""整合測試：真的 Chrome ＋ 真的 run_audit，對本機的模擬校務系統從登入跑到分析。
需要 nodriver、ddddocr 與 Chrome，且設定 RUN_E2E=1 才會執行（CI 預設不跑）。
模擬的是頁面結構與流程，不是真實校務系統；內容用 112 學年度轉學生（含抵免）的畫面資料。"""
import asyncio
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

pytestmark = pytest.mark.skipif(os.environ.get("RUN_E2E") != "1", reason="設定 RUN_E2E=1 才跑整合測試")


def transfer_student_rows():
    from test_plan_table import plan_row as P
    r = [P("", "", 2, "2-校必", "112-1", "9912D1", "大學體育(1)", 2, "2-校必", "", status="抵免", first=True),
         P("", "", 2, "2-校必", "112-2", "9912E1", "大學體育(2)", 2, "2-校必", "", status="抵免", period="1122")]
    for i, (per, code, pp) in enumerate([("112-1", "961071", "1121"), ("112-2", "961081", "1122"),
                                         ("113-1", "962091", "1131"), ("113-2", "963011", "1132")], 1):
        r.append(P("", "", 2, "2-校必", per, code, f"大學英文({i})", 2, "2-校必", "", status="抵免", period=pp))
    r += [P("971011", "國文(1)", 2, "2-校必", "112-1", "971011", "國文(1)", 2, "2-校必", "", status="抵免"),
          P("971021", "國文(2)", 2, "2-校必", "112-2", "971021", "國文(2)", 2, "2-校必", "", status="抵免", period="1122"),
          P("9721K1", "家庭科學", 1, "2-校必", period="1131")]
    r += [P("2811A1", "經濟學", 2, "3-院必", "114-1", "2811A1", "28-經濟學", 2, "3-院必", "78"),
          P("2811C1", "商事法", 2, "3-院必", "114-1", "2811C1", "28-商事法", 2, "3-院必", "84"),
          P("2811B1", "微積分", 3, "3-院必", "112-1", "2811B1", "微積分", 3, "3-院必", "", status="抵免"),
          P("2811D1", "會計學", 2, "3-院必", period="1122"),
          P("2811E1", "管理學", 3, "3-院必", "114-2", "2811E1", "28-管理學", 3, "3-院必", "82", period="1122"),
          P("2821B1", "統計學", 3, "3-院必", period="1131"),
          P("2841C1", "企業倫理", 2, "3-院必", "114-1", "2841C1", "28-企業倫理", 2, "3-院必", "81", period="1141"),
          P("2832F1", "專業英文(一)", 2, "3-院必", "114-2", "2832F1", "28-專業英文(一)", 2, "3-院必", "87", period="1142"),
          P("2842D1", "專業英文(二)", 2, "3-院必", period="1151")]
    for c, n, sem in [("2811M1", "程式設計", "114-1"), ("2811W1", "數位媒體概論", "114-1"), ("2811Y1", "計算機概論與網頁設計", "114-1"),
                      ("2811Q1", "動態網頁設計", "114-2"), ("2811U1", "資訊法律與資訊倫理", "114-2"), ("2821L1", "物件導向程式設計", "114-2"),
                      ("2831C1", "系統分析與設計", "114-1"), ("2841D1", "資訊安全", "114-1"), ("2831A1", "專題（一）", "114-2"),
                      ("2831R1", "網際網路圖學", "114-2")]:
        r.append(P(c, n, 2, "4-系必", sem, c, "28-" + n, 2, "4-系必", "80"))
    for c, n, sem in [("283101", "物聯網實務與安全", "114-1"), ("2832A1", "高等資料庫", "114-1"), ("2821U1", "高等資訊網路", "114-2"),
                      ("2831E1", "資料採礦與商業智慧", "114-2"), ("2831M1", "行動裝置程式設計", "114-2"), ("2832E1", "人工智慧與深度學習", "114-2")]:
        r.append(P("", "", 2, "7-選修", sem, c, "28-" + n, 2, "7-選修", "85"))
    # 同一門課又出現在深化學程區塊，不能重複算
    r.append(P("2821U1", "高等資訊網路", 2, "必修", "114-2", "2821U1", "高等資訊網路", 2, "7-選修", "78", period="1131"))
    return r


def test_full_flow_against_mock_school():
    pytest.importorskip("nodriver")
    pytest.importorskip("ddddocr")
    from mock_school.server import start
    from src.core import scraper

    from test_history import hist_page
    hist = hist_page([(112, [("必", "經濟學", "-", "---", "2", "42")]), (113, [("必", "統計學", "3", "58", "-", "---")])])
    srv = start(transfer_student_rows(), [("4-系必", "2841A1", "專題（二）", 2)], hist_html=hist)
    try:
        scraper.SCHOOL_BASE_URL = f"http://127.0.0.1:{srv.server_address[1]}"
        result = asyncio.run(scraper.run_audit("A112280127", "dummy-password", False, True, cohort=112))
    finally:
        srv.shutdown()

    assert result is not None, "登入流程沒有走通"
    d = result["done"]
    assert (d["校必"], d["院必"], d["系必"]) == (16, 14, 20)
    assert d["系選"] == 12
    assert result["curr"]["系必"] == 2
    assert result["step1"]["dep"] == "通過"
    assert result["student_class"] == "資訊科技與管理學系四年乙班"
    assert result["rules_meta"]["dept_code"] == "280" and result["rules_meta"]["cohort"] == 112
    # 歷年成績（SD0101）：不及格的課出現在清單，且標示尚未重修及格
    assert result["history_source"] == "SD0101"
    assert [d["name"] for d in result["failed_detail"]] == ["經濟學", "統計學"] or {d["name"] for d in result["failed_detail"]} == {"經濟學", "統計學"}
    assert all(not d["resolved"] for d in result["failed_detail"])


def _run(srv, scraper):
    scraper.SCHOOL_BASE_URL = f"http://127.0.0.1:{srv.server_address[1]}"
    return asyncio.run(scraper.run_audit("A112280127", "dummy-password", False, True, cohort=112))


def test_captcha_wrong_retries_until_login():
    """驗證碼連錯 4 次（超過舊版的 3 次上限）仍會持續重試直到登入成功。"""
    pytest.importorskip("nodriver"); pytest.importorskip("ddddocr")
    from mock_school.server import start
    from src.core import scraper
    srv = start(transfer_student_rows(), [("4-系必", "2841A1", "專題（二）", 2)])
    srv.state["captcha_fails"] = 4
    try:
        result = _run(srv, scraper)
    finally:
        srv.shutdown()
    assert result is not None and srv.state["posts"] == 5
    assert any("驗證碼錯誤" in m for m in scraper.PROGRESS)


def test_wrong_password_stops_immediately():
    """帳密錯誤只送 1 次就停，不重試（避免帳號被鎖）。"""
    pytest.importorskip("nodriver"); pytest.importorskip("ddddocr")
    from mock_school.server import start
    from src.core import scraper
    srv = start(transfer_student_rows(), [])
    srv.state["bad_password"] = True
    try:
        with pytest.raises(scraper.LoginError):
            _run(srv, scraper)
    finally:
        srv.shutdown()
    assert srv.state["posts"] == 1
