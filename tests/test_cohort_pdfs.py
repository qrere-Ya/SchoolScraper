"""106–115 學年度資管系日間學士班：用真實的課程計畫 PDF／網頁（tests/fixtures）逐屆驗證。

fixtures 全是 2026-12-16 從 https://regcurr.usc.edu.tw 下載的原檔，測試全程不連網。
EXPECTED 的數字是人工對照 PDF「學分數規範」寫下的，與 tools/build_seeds.py 的輸出互相獨立。
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.core import regcurr, rules
from src.core.scraper import analyze_html

FIX = os.path.join(ROOT, "tests", "fixtures")
BASE = "https://regcurr.usc.edu.tw"

# 學年: (畢業總學分, 校必, 院必, 系必, 選修, 系選最低, 通識, 校必含通識)
EXPECTED = {
    106: (128, 28, 24, 41, 35, 15, 10, True),    # 網站沒有學士班 PDF：校必依使用者說明，其餘暫代 107
    107: (128, 28, 24, 41, 35, 15, 10, True),
    108: (128, 20, 24, 41, 35, 15, 8, False),
    109: (128, 20, 24, 41, 35, 15, 8, False),
    110: (128, 18, 24, 41, 35, 15, 10, False),
    111: (128, 18, 24, 41, 35, 15, 10, False),
    112: (128, 18, 21, 41, 38, 15, 10, False),
    113: (128, 18, 21, 41, 38, 22, 10, False),
    114: (128, 18, 21, 41, 38, 22, 10, False),
    115: (128, 18, 18, 44, 38, 22, 10, False),
}
PARSEABLE = [108, 109, 110, 111, 112, 113, 114, 115]   # pypdf 文字層可直接解析
PDF_URLS = {
    106: BASE + "/var/file/59/1059/img/93/854550083.pdf",   # 106 頁面上唯一的「資訊科技與管理學系」＝碩士班
    107: BASE + "/var/file/59/1059/img/514911765.pdf",
    108: BASE + "/var/file/59/1059/img/75/158913673.pdf",
    109: BASE + "/var/file/59/1059/img/75/308986134.pdf",
    110: BASE + "/var/file/59/1059/img/474/280_A_110_20241217.pdf",
    111: BASE + "/var/file/59/1059/img/474/280_A_111_20241217.pdf",
    112: BASE + "/var/file/59/1059/img/474/280_A_112_20241217.pdf",
    113: BASE + "/var/file/59/1059/img/474/280_A_113_20250609.pdf",
    114: BASE + "/var/file/59/1059/img/474/280_A_114_20260714.pdf",
    115: BASE + "/var/file/59/1059/img/474/280_A_115_20260714.pdf",
}
PAGE_IDS = {115: 33948, 114: 27955, 113: 23382, 112: 14838, 111: 20807,
            110: 20806, 109: 20805, 108: 20804, 107: 2700, 106: 2701}


def _read(*parts, mode="r"):
    kw = {} if "b" in mode else {"encoding": "utf-8"}
    with open(os.path.join(FIX, *parts), mode, **kw) as f:
        return f.read()


def _pdf_path(year):
    return "106_page_link_is_master.pdf" if year == 106 else f"{year}_itm_bachelor.pdf"


def _seed(year):
    with open(os.path.join(ROOT, "src", "rules", "seed", f"{year}.json"), encoding="utf-8") as f:
        return json.load(f)


def _req_tuple(parsed):
    r = parsed["req"]
    return (parsed.get("graduation_total"), r.get("校必"), r.get("院必"), r.get("系必"), r.get("選修"), r.get("系選"))


# ---------- 解析真實 PDF ----------

@pytest.mark.parametrize("year", PARSEABLE)
def test_parse_real_pdf(year):
    parsed = regcurr.parse_requirements(regcurr.pdf_text(_read("pdf", _pdf_path(year), mode="rb")))
    total, school, college, dept, elective, dept_elec, ge, merged = EXPECTED[year]
    assert parsed["scope"] == "bachelor"
    assert _req_tuple(parsed) == (total, school, college, dept, elective, dept_elec)
    assert parsed["ge"]["total"] == ge
    assert parsed["school_required_includes_ge"] is merged
    assert sorted(parsed["parsed_fields"]) == sorted(["校必", "院必", "系必", "選修", "系選"])


def test_107_text_layer_is_garbled_so_ocr_text_is_used():
    # 真實 PDF 的文字層是亂碼：runtime 解析不到任何欄位，會退回 seed
    garbled = regcurr.parse_requirements(regcurr.pdf_text(_read("pdf", "107_itm_bachelor.pdf", mode="rb")))
    assert garbled["req"] == {} and garbled["scope"] == "unknown"
    # tools/build_seeds.py 用 OCR 讀出的文字，解析結果要等於 107 的數值，且標記校必含通識
    parsed = regcurr.parse_requirements(_read("ocr", "107.txt"))
    assert _req_tuple(parsed) == EXPECTED[107][:6]
    assert parsed["ge"]["total"] == 10 and parsed["school_required_includes_ge"] is True


def test_106_page_only_has_master_pdf():
    parsed = regcurr.parse_requirements(regcurr.pdf_text(_read("pdf", _pdf_path(106), mode="rb")))
    assert parsed["scope"] == "master"


def test_ge_total_matches_common_course_note_106():
    """106 通識說明（博雅精選 10 學分、五大學群各一門）。"""
    from pypdf import PdfReader
    import io
    text = "".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(_read("pdf", "106_common_ge_note.pdf", mode="rb"))).pages)
    flat = "".join(text.split())
    assert "106學年度日間部大一新生通識課程學分說明" in flat
    assert "五大學群至少各" in flat and "合計10學分" in flat


# ---------- 找連結（真實網頁） ----------

@pytest.mark.parametrize("year", sorted(PDF_URLS))
def test_find_pdf_url_on_real_page(year):
    url = regcurr.find_pdf_url(f"{BASE}/p/405-1059-{PAGE_IDS[year]},c416.php?Lang=zh-tw", year,
                               html=_read("pages", f"{year}.html"))
    assert url == PDF_URLS[year]


def test_find_year_page_on_real_index(monkeypatch):
    class R:
        text = _read("pages", "index.html")
        def raise_for_status(self): pass
    monkeypatch.setattr(regcurr, "_get", lambda url, timeout: R())
    for year, pid in PAGE_IDS.items():
        assert regcurr.find_year_page(year).endswith(f"405-1059-{pid},c416.php?Lang=zh-tw")
    assert regcurr.find_year_page(99) is None


# ---------- 端到端（網址 → 頁面 → PDF → 規則），全部用本機 fixtures ----------

@pytest.fixture
def offline_site(monkeypatch):
    by_pdf = {u: _pdf_path(y) for y, u in PDF_URLS.items()}

    class R:
        def __init__(self, text="", content=b""):
            self.text, self.content = text, content
        def raise_for_status(self): pass

    def fake_get(url, timeout):
        if url == regcurr.INDEX_URL:
            return R(text=_read("pages", "index.html"))
        for y, pid in PAGE_IDS.items():
            if f"405-1059-{pid}," in url:
                return R(text=_read("pages", f"{y}.html"))
        if url in by_pdf:
            return R(content=_read("pdf", by_pdf[url], mode="rb"))
        raise AssertionError(f"unexpected url {url}")
    monkeypatch.setattr(regcurr, "_get", fake_get)


@pytest.mark.parametrize("year", PARSEABLE)
def test_fetch_rules_end_to_end(offline_site, year):
    got = regcurr.fetch_rules(year)
    total, school, college, dept, elective, dept_elec, ge, merged = EXPECTED[year]
    assert _req_tuple(got) == (total, school, college, dept, elective, dept_elec)
    assert got["source_url"] == PDF_URLS[year] and got["verified"] is True
    assert got["ge"]["total"] == ge and got["school_required_includes_ge"] is merged


@pytest.mark.parametrize("year", [106, 107])
def test_fetch_rules_fails_cleanly_so_seed_is_used(offline_site, year):
    """106 只有碩士班檔案、107 文字層亂碼：抓取回傳 None，由 seed 規則接手。"""
    assert regcurr.fetch_rules(year) is None


# ---------- seed 規則檔 ----------

@pytest.mark.parametrize("year", sorted(EXPECTED))
def test_seed_file(year):
    seed = _seed(year)
    total, school, college, dept, elective, dept_elec, ge, merged = EXPECTED[year]
    assert seed["year"] == year
    assert seed["graduation_total"] == total
    assert seed["req"] == {"校必": school, "院必": college, "系必": dept, "選修": elective, "系選": dept_elec}
    assert seed["ge"]["total"] == ge
    assert seed["school_required_includes_ge"] is merged
    assert seed["ge"]["must_have"] == []
    if year == 106:   # 沒有可核對的 PDF，不可標 verified
        assert seed["verified"] is False and seed["assumed_from"] == 107
    else:
        assert seed["verified"] is True and seed["evidence"] and seed["source_url"] == PDF_URLS[year]


@pytest.mark.parametrize("year", PARSEABLE)
def test_seed_equals_what_the_runtime_parser_reads(year):
    parsed = regcurr.parse_requirements(regcurr.pdf_text(_read("pdf", _pdf_path(year), mode="rb")))
    seed = _seed(year)
    assert seed["req"] == parsed["req"] and seed["graduation_total"] == parsed["graduation_total"]


@pytest.mark.parametrize("year", sorted(EXPECTED))
def test_credit_components_add_up_to_graduation_total(year):
    """校必（含或不含通識）＋通識＋院必＋系必＋選修 ＝ 畢業總學分，抓錯任何一格都會失敗。"""
    r, _ = rules.resolve_rules(year, allow_network=False)
    ge = 0 if r["school_required_includes_ge"] else r["ge"]["total"]
    assert sum(r["req"][k] for k in ("校必", "院必", "系必", "選修")) + ge == r["graduation_total"]


@pytest.mark.parametrize("year", sorted(EXPECTED))
def test_resolve_rules_uses_exact_seed(year):
    r, meta = rules.resolve_rules(year, allow_network=False)
    assert r["year"] == year and meta["source"] == "seed"
    assert meta["verified"] is (year != 106)
    assert bool(meta["warning"]) is (year == 106)


# ---------- 分析引擎：校必含通識要分開處理 ----------

@pytest.mark.parametrize("year", [106, 107])
def test_engine_splits_school_required_from_ge_for_106_107(year):
    r, m = rules.resolve_rules(year, allow_network=False)
    d = analyze_html("", "", rules=r, rules_meta=m, current_sem=(year + 1, 1))
    assert r["req"]["校必"] == 28                    # 規則檔保留官方原值
    assert d["req"]["校必"] == 18                    # 引擎扣掉通識 10 學分
    assert d["req"]["通識_未分類"] == 10
    assert d["futu"]["校必"] == 18
    assert d["rules_meta"]["school_required_includes_ge"] is True
    assert "已含通識 10 學分" in d["rules_meta"]["school_required_note"]


@pytest.mark.parametrize("year", [108, 110, 112, 115])
def test_engine_leaves_other_cohorts_alone(year):
    r, m = rules.resolve_rules(year, allow_network=False)
    d = analyze_html("", "", rules=r, rules_meta=m, current_sem=(year + 1, 1))
    assert d["req"]["校必"] == r["req"]["校必"]
    assert d["rules_meta"]["school_required_includes_ge"] is False
    assert d["rules_meta"]["school_required_note"] == ""
    assert d["req"]["通識_未分類"] == r["ge"]["total"]
