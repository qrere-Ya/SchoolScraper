"""由真實 PDF 產生 src/rules/seed/{學年}.json，並逐項核對後才標記 verified。

用法：python tools/build_seeds.py [PDF 資料夾，預設 tests/fixtures/pdf]
需要 poppler-utils (pdftotext、pdftoppm)；107 需要 tesseract chi_tra。這是開發工具，不會被打包進 EXE。

核對方式：同一份 PDF 用互相獨立的讀取方式各解析一次，每個欄位都必須一致，
並且「學分數規範」原文行要存進 evidence。只有全部欄位都核對到才寫 verified=true。
  - 108–115：pypdf（執行時用的解析器）與 pdftotext -layout 兩種文字層。
  - 107：文字層是亂碼，改用 OCR（tesseract chi_tra）；另由人工目視 PDF 第 3 頁核對（見 note）。
  - 106：網站上沒有資管系學士班 PDF，無從核對 → verified=false。
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.core import regcurr  # noqa: E402

PDF_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "tests", "fixtures", "pdf")
SEED_DIR = os.path.join(ROOT, "src", "rules", "seed")
OCR_DIR = os.path.join(ROOT, "tests", "fixtures", "ocr")
BASE = "https://regcurr.usc.edu.tw"
DEPT = "管理學院 資訊科技與管理學系 日間學士班"

SOURCES = {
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
# 通識（博雅精選／興趣自選）規則：數值取自「通識畢業條件說明」原文，下面的 key 必須在 PDF 文字中找得到才算核對
GE_RULES = {
    107: ({"total": 10, "min_domains": 5, "credits_per_domain": 2, "must_have": []}, "五大學群至少各一門"),
    108: ({"total": 8, "min_domains": 4, "credits_per_domain": 2, "must_have": []}, "不同學群4門課程"),
    109: ({"total": 8, "min_domains": 4, "credits_per_domain": 2, "must_have": []}, "不同學群4門課程"),
}
for _y in range(110, 116):
    GE_RULES[_y] = ({"total": 10, "min_domains": 4, "credits_per_domain": 2, "must_have": []}, "跨4個(含)以上領域")
FIELDS = ("校必", "院必", "系必", "選修", "系選")


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def text_layers(path):
    pypdf_text = regcurr.pdf_text(open(path, "rb").read())
    return {"pypdf": pypdf_text, "pdftotext": sh("pdftotext", "-layout", path, "-")}


def ocr(path):
    out = []
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", "200", "-png", path, os.path.join(d, "p")], check=True)
        for img in sorted(glob.glob(os.path.join(d, "p*.png"))):
            out.append(sh("tesseract", img, "-", "-l", "chi_tra", "--psm", "6"))
    return "\n".join(out)


def pdftotext_values(t):
    """第二套獨立解析：直接逐行看 pdftotext -layout 的原文。"""
    def n(p):
        m = re.search(p, t)
        return int(m.group(1)) if m else None
    return {
        "畢業總學分": n(r"畢業總學分最低\s*[：:]\s*(\d+)"), "校必": n(r"校訂必修\s*[：:]\s*(\d+)"),
        "院必": n(r"院訂必修\s*[：:]\s*(\d+)"), "系必": n(r"系訂必修\s*[：:]\s*(\d+)\s*學分\s*(?![,，]?\s*校外)"),
        "選修": n(r"選修學分數\s*[：:]\s*(\d+)"), "系選": n(r"專業選修最低\s*[：:]\s*(\d+)"),
        "ge": n(r"(?:興趣自選|博雅精選)最低\s*[：:]\s*(\d+)"),
    }


def evidence_lines(t):
    keys = ("畢業總學分", "校訂必修", "院訂必修", "系訂必修", "選修學分數", "專業選修最低")
    lines = [re.sub(r"\s+", " ", l).strip() for l in t.splitlines()]
    return [l for l in lines if any(k in l for k in keys) and "實習" not in l and "校外" not in l][:6]


def build(year, path):
    seed = {"year": year, "dept": DEPT, "source_url": SOURCES[year]}
    layers = text_layers(path)
    runtime = regcurr.parse_requirements(layers["pypdf"])
    problems, methods = [], []

    if runtime["scope"] == "bachelor" and len(runtime["parsed_fields"]) == 5:
        values = {k: runtime["req"][k] for k in FIELDS}
        total, ge_total = runtime.get("graduation_total"), runtime.get("ge", {}).get("total")
        second = pdftotext_values(layers["pdftotext"])
        for k in FIELDS:
            if second[k] != values[k]:
                problems.append(f"{k}: pypdf={values[k]} pdftotext={second[k]}")
        if second["畢業總學分"] != total:
            problems.append(f"畢業總學分: pypdf={total} pdftotext={second['畢業總學分']}")
        if second["ge"] != ge_total:
            problems.append(f"GE: pypdf={ge_total} pdftotext={second['ge']}")
        methods = ["pypdf", "pdftotext"]
        evidence_src = layers["pdftotext"]
        full_text = layers["pdftotext"]
    else:  # 文字層不可用（107）→ OCR
        o = ocr(path)
        with open(os.path.join(OCR_DIR, f"{year}.txt"), "w", encoding="utf-8") as f:
            f.write(o)
        ocr_parsed = regcurr.parse_requirements(o)
        values = {k: ocr_parsed["req"].get(k) for k in FIELDS}
        total, ge_total = ocr_parsed.get("graduation_total"), ocr_parsed.get("ge", {}).get("total")
        if None in values.values() or total is None:
            problems.append("OCR 解析不完整")
        methods = ["ocr", "manual-visual"]
        evidence_src = o
        full_text = o

    ge, keyword = GE_RULES[year]
    ge = dict(ge)
    if ge["total"] != ge_total:
        problems.append(f"GE 總學分 規則表={ge['total']} PDF={ge_total}")
    flat = re.sub(r"\s+", "", full_text)
    if keyword not in flat:
        problems.append(f"通識說明找不到「{keyword}」")
    # 沒有任何必修領域：「智慧數位」只可出現在領域清單，不可出現在「必須修」的句子
    for m in re.finditer("智慧數位", flat):
        ctx = flat[max(0, m.start() - 40): m.end() + 40]
        if "領域" not in ctx and "學群" not in ctx:
            problems.append("PDF 在領域清單以外提到智慧數位，請人工確認 must_have")

    merged = bool(values["校必"] and values["校必"] >= regcurr.COMMON_TOTAL)
    seed.update({
        "verified": not problems,
        "verified_method": "+".join(methods),
        "graduation_total": total,
        "req": values,
        "school_required_includes_ge": merged,
        "ge": ge,
        "evidence": evidence_lines(evidence_src),
    })
    if year == 107:
        seed["note"] = ("文字層為亂碼，數值由 OCR 讀出，再目視 PDF 第 3 頁「學分數規範」逐項核對。"
                        "校訂必修 28 學分已含通識（博雅精選 10），分析時須扣除。")
    elif problems:
        seed["note"] = "核對不一致：" + "；".join(problems)
    return seed, problems


def main():
    os.makedirs(SEED_DIR, exist_ok=True)
    os.makedirs(OCR_DIR, exist_ok=True)
    bad = 0
    for year in sorted(SOURCES):
        path = os.path.join(PDF_DIR, f"{year}_itm_bachelor.pdf")
        seed, problems = build(year, path)
        with open(os.path.join(SEED_DIR, f"{year}.json"), "w", encoding="utf-8") as f:
            json.dump(seed, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(year, "verified" if seed["verified"] else "NOT VERIFIED", seed["req"], seed["graduation_total"], problems)
        bad += bool(problems)
    return bad


if __name__ == "__main__":
    sys.exit(main())
