import os
import re
import asyncio
import tempfile
from bs4 import BeautifulSoup

from src.core import rules as rules_mod
from src.core.browser_finder import find_browser
from src.core import runlog
from src.core import depts

# 學校「修課規劃表」的計畫選別欄（例如「3-院必」）。校必／院必／系必的已修學分以這欄為準，
# 而不是每門課當時登記的選別，兩者不一致時（改制、抵免、跨系認列）才不會歸錯類。
PLAN_CATS = {"2-校必": "校必", "3-院必": "院必", "4-系必": "系必"}

GE_DOMAINS = ["自然科學", "人文思維", "美學涵養", "公民社會", "全球視野", "智慧數位", "外語學用", "健康促進"]


def cell(cols, i):
    """取第 i 欄文字（支援負數），欄位不夠時回傳空字串。"""
    try:
        return cols[i].text.strip()
    except IndexError:
        return ""


def get_empty_summary():
    return {
        "校必": 0, "通識_自然科學": 0, "通識_人文思維": 0, "通識_美學涵養": 0, "通識_公民社會": 0,
        "通識_全球視野": 0, "通識_智慧數位": 0, "通識_外語學用": 0, "通識_健康促進": 0,
        "通識_未分類": 0, "院必": 0, "系必": 0, "選修": 0, "系選": 0, "非系選": 0, "其他": 0
    }


def categorize_credit(summary_dict, c_type, crd, remark, course_code, dept_prefixes=("28", "ITM"),
                      others=None, name=""):
    if "校必" in c_type or c_type == "校": summary_dict["校必"] += crd
    elif "院必" in c_type or c_type == "院": summary_dict["院必"] += crd
    elif "系必" in c_type or "組必" in c_type or "必修" in c_type or c_type == "必": summary_dict["系必"] += crd
    elif "通識" in c_type or c_type == "通":
        for d in GE_DOMAINS:
            if d in remark:
                summary_dict[f"通識_{d}"] += crd
                break
        else:
            summary_dict["通識_未分類"] += crd
    elif "選修" in c_type or c_type == "選":
        summary_dict["選修"] += crd
        if course_code.startswith(tuple(dept_prefixes)): summary_dict["系選"] += crd
        else: summary_dict["非系選"] += crd
    else:
        summary_dict["其他"] += crd
        if others is not None:
            others.append(f"{name or course_code} ({c_type or '無選別'}) {crd}學分")


def check_passing_grade(grade_str):
    valid_text = ["抵免", "通過", "及格", "抵", "免修", "免"]
    if grade_str.isdigit() and int(grade_str) >= 60: return True
    if any(text in grade_str for text in valid_text): return True
    return False


def is_passed(grade_str, status_str=""):
    """通過 = 成績及格，或「狀態」欄標示抵免／免修（轉學抵免的課成績欄是空的，抵免寫在狀態欄）。"""
    return check_passing_grade(grade_str) or any(x in status_str for x in ("抵免", "免修"))


def bucket_of(c_type, crd, remark, code, prefixes):
    """這門課會被歸到哪一類（校必／院必／系必／通識／系選／選修…），給「修習中課程明細」顯示用。"""
    tmp = get_empty_summary()
    categorize_credit(tmp, c_type, 1, remark, code, prefixes)   # 用 1 學分試算，0 學分的課才分得出類別
    hit = [k for k, v in tmp.items() if v and k not in ("系選", "非系選")]
    label = hit[0] if hit else "其他"
    if label.startswith("通識_"): label = "通識"
    if label == "選修" and tmp["系選"]: label = "系選"
    return label


def grade_status(g):
    """歷年成績欄文字 → 'pass'／'fail'／None（未出成績）。「0 缺曠時數達1/3」這類以 0 分計的也算不及格。"""
    g = (g or "").strip()
    if g in ("", "-", "---"):
        return None
    if any(x in g for x in ("抵免", "免修", "通過", "及格")) and "不及格" not in g and "未通過" not in g:
        return "pass"
    m = re.match(r"^(\d+(?:\.\d+)?)", g)
    if m:
        return "pass" if float(m.group(1)) >= 60 else "fail"
    if any(x in g for x in ("停修", "未通過", "不及格", "缺曠")):
        return "fail"
    return None


def _norm(name):
    return re.sub(r"\s+", "", (name or "").replace("（", "(").replace("）", ")"))


def parse_history(html):
    """解析 SD0101 歷年成績查詢：每學年一區塊，列為 [選別, 科目, 上學期學分, 上學期成績, 下學期學分, 下學期成績]。
    SD0103 計畫表只列「要算分的課」，不及格、停修、缺曠不會出現，所以要靠這頁才看得到完整紀錄。
    回傳 [{sem, name, type, credit, grade, status}]，依學期排序。"""
    soup = BeautifulSoup(html or "", "lxml")
    year, recs = None, []
    for tr in soup.find_all("tr"):
        tds = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
        if not tds:
            continue
        m = re.search(r"(\d{2,3})\s*學年", tds[0])
        if m and len(tds) <= 3:
            year = int(m.group(1)); continue
        if year is None or len(tds) != 6:
            continue
        typ, name, c1, g1, c2, g2 = tds
        if not name or name == "科目" or typ == "選別":
            continue
        for term, (c, g) in ((1, (c1, g1)), (2, (c2, g2))):
            st = grade_status(g)
            if c.isdigit() and st:
                recs.append({"sem": f"{year}-{term}", "name": name, "type": typ, "credit": int(c),
                             "grade": g, "status": st})
    return recs


def summarize_failures(recs, current_names=()):
    """從歷年成績挑出不及格／停修，並標示後來有沒有重修通過（或本學期修習中）。未解決的排在前面。"""
    cur = {_norm(n) for n in current_names}
    out = []
    for r in recs:
        if r["status"] != "fail":
            continue
        later = next((x for x in recs if x["status"] == "pass" and _norm(x["name"]) == _norm(r["name"])
                      and rules_mod.parse_sem(x["sem"]) and rules_mod.parse_sem(r["sem"])
                      and rules_mod.parse_sem(x["sem"]) > rules_mod.parse_sem(r["sem"])), None)
        d = dict(r, resolved=bool(later), resolved_sem=later["sem"] if later else "",
                 resolved_grade=later["grade"] if later else "", in_progress=_norm(r["name"]) in cur and not later)
        out.append(d)
    out.sort(key=lambda d: (d["resolved"] or d["in_progress"], d["sem"]))
    return out


def failure_line(d):
    base = f"[{d['sem']}] {d['name']} ({d['type']}) {d['credit']}學分 - {d['grade']}"
    if d["resolved"]:
        return f"✅ {base}　（已於 {d['resolved_sem']} 重修通過，{d['resolved_grade']} 分）"
    if d["in_progress"]:
        return f"🔄 {base}　（本學期重修中）"
    return f"⚠️ {base}　← 尚未重修及格"


def stage_labels(current, cohort, years):
    """依「目前學期」動態產生三個階段的標籤，不再寫死學期。"""
    remain = rules_mod.remaining_semesters(current, cohort, years)
    prev = rules_mod.sem_add(current, -1)
    if not remain:
        futu = "無剩餘學期（已達標準修業年限）"
    elif len(remain) == 1:
        futu = f"尚待修習({rules_mod.sem_str(remain[0])})"
    elif len(remain) == 2:
        futu = f"尚待修習({rules_mod.sem_str(remain[0])}及{rules_mod.sem_str(remain[1])})"
    else:
        futu = f"尚待修習({rules_mod.sem_str(remain[0])}至{rules_mod.sem_str(remain[-1])})"
    return {
        "done": f"已完成({rules_mod.sem_str(prev)}前)",
        "curr": f"修習中({rules_mod.sem_str(current)})",
        "futu": futu,
    }, remain


def evaluate(futu_credits, has_missing, remain, last, capacity):
    """畢業情況評估。每學期可修學分與暑修上限來自規則檔，不再寫死 45/54。"""
    cap = len(remain) * capacity["per_semester"]
    summer = capacity["summer"]
    last_s = rules_mod.sem_str(last)
    if futu_credits == 0 and not has_missing:
        return {"code": "done", "text": "✅ 條件已完全滿足"}
    if futu_credits <= cap:
        return {"code": "ok", "text": f"✅ 預計 {last_s} 學期結束前可修完總畢業學分數"}
    if futu_credits <= cap + summer:
        return {"code": "summer", "text": f"⚡ 預計 {last_s} 學期後暑修可畢業"}
    return {"code": "delay", "text": "❌ 延修"}


# 運動績優生（體保生）：計畫表備註寫明「須至少於運動與健康促進領域修畢『運動代表隊-運動專項訓練(1)-(4)』8 學分，
# 不受領域限制」。經學校回覆（使用者本人，運動績優生）：通識只需修運動專項訓練 8 學分，體育興趣選項不需修。
ATHLETE_KEYWORDS = ("運動專項訓練", "運動代表隊")
ATHLETE_GE_CREDITS = 8


class NeedDept(RuntimeError):
    """認不出是哪個學系（或是音樂、媒傳這種要自己選組別的系），必須由使用者在畫面選擇。"""


def parse_student_header(html):
    """讀 SD0103 抬頭：「A28042 資訊科技與管理學系四年乙班 A112280042 葉君緯 學習計畫適用學年度:112」。
    只取班級、適用學年度與學系代碼；姓名、學號不往下傳。讀不到的欄位回傳 None／空字串。"""
    text = BeautifulSoup(html or "", "lxml").get_text(" ", strip=True)
    out = {"class_label": "", "plan_year": None, "dept_code": None}
    m = re.search(r"學習計畫適用學年度\s*[:：]\s*(\d{3})", text)
    if m:
        out["plan_year"] = int(m.group(1))
    m = re.search(r"([\u4e00-\u9fff]{2,16}(?:學系|學程)[\u4e00-\u9fff]{0,10}?班)", text)
    if m:
        out["class_label"] = m.group(1)
        out["dept_code"] = depts.code_from_name(m.group(1))
    return out


def analyze_html(html_sd, html_sc, rules=None, current_sem=None, rules_meta=None, athlete=None, html_hist=None):
    """athlete：None＝依課程名稱自動偵測（有運動專項訓練／運動代表隊課程就視為運動績優生）、True／False＝手動指定。"""
    if rules is None:
        rules, rules_meta = rules_mod.resolve_rules(None, allow_network=False)
    cohort = rules["year"]
    years = rules.get("years_to_graduate", 4)
    prefixes = rules.get("dept_course_prefixes", ["28", "ITM"])
    ge = rules["ge"]
    detected = any(k in (html_sd or "") or k in (html_sc or "") for k in ATHLETE_KEYWORDS)
    is_athlete = detected if athlete is None else bool(athlete)
    train_done = train_curr = 0          # 運動專項訓練已修／修習中學分
    curr_courses = []                    # 這學期（SC0106）讀到的每一門課，供畫面逐門核對
    train_courses, health_other = [], []  # 計入的專項訓練課程；同領域但課名不是專項訓練的課程（供使用者核對）
    pe_exempt = {}                       # 運動績優生免修的校必體育列：plan key -> (名稱, 學分)

    req = get_empty_summary()
    req.update({k: rules["req"][k] for k in ("校必", "院必", "系必", "選修", "系選")})
    req["通識_未分類"] = ge["total"]
    # 106、107 學年度的「校訂必修 28」把通識（博雅精選）合併計算：校必與通識分開統計，所以校必要扣掉通識學分
    school_required_note = ""
    if rules.get("school_required_includes_ge"):
        req["校必"] = max(0, rules["req"]["校必"] - ge["total"])
        school_required_note = (f"{cohort} 學年度計畫表的校訂必修 {rules['req']['校必']} 學分已含通識 {ge['total']} 學分，"
                                f"校必實際為 {req['校必']} 學分，通識 {ge['total']} 學分另列。")
    data = {
        "step1": {"cht": "未取得", "eng": "未取得", "phy": "未取得", "dep": "未取得"},
        "req": req, "done": get_empty_summary(), "curr": get_empty_summary(), "futu": get_empty_summary(),
        "failed_courses": [], "missing_courses": [], "other_courses": [],
    }

    current_codes, current_names = set(), set()
    if html_sc:
        soup_sc = BeautifulSoup(html_sc, "lxml")
        curr_table = soup_sc.find("table", id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1")
        if curr_table:
            for row in curr_table.find_all("tr")[1:]:
                cols = row.find_all("td")
                if len(cols) < 12: continue
                c_type, crd_str, remark = cols[1].text.strip(), cols[5].text.strip(), cols[11].text.strip()
                code_raw, name_raw = cols[2].text.strip(), cols[3].text.strip().replace("Ｏ", "").strip()
                if code_raw and code_raw in current_codes: continue  # 同一門課在課表出現多列（多班、重複列）只算一次
                current_codes.add(code_raw); current_names.add(name_raw)
                crd = int(crd_str) if crd_str.isdigit() else 0
                categorize_credit(data["curr"], c_type, crd, remark, code_raw, prefixes,
                                  data["other_courses"], name_raw)
                curr_courses.append({"name": name_raw, "type": c_type, "credit": crd,
                                     "bucket": bucket_of(c_type, crd, remark, code_raw, prefixes)})
                if "運動專項訓練" in name_raw:
                    train_curr += crd; train_courses.append(f"{name_raw} {crd}學分（修習中）")
                elif "健康促進" in remark and ("通識" in c_type or c_type == "通"):
                    health_other.append(f"{name_raw} {crd}學分（修習中）")

    sems_seen = []
    if html_sd:
        soup_sd = BeautifulSoup(html_sd, "lxml")

        threshold_table = soup_sd.find("table", id="ContentPlaceHolder1_ContentPlaceHolder1_GridView3")
        if threshold_table:
            rows = threshold_table.find_all("tr")
            if len(rows) >= 2:
                statuses = [td.text.strip() for td in rows[1].find_all("td")]
                if len(statuses) >= 4: data["step1"] = {"dep": statuses[0], "phy": statuses[1], "cht": statuses[2], "eng": statuses[3]}

        passed_codes, passed_names = set(), set()
        course_table = soup_sd.find("table", id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1")
        if course_table:
            for row in course_table.find_all("tr")[1:]:
                cols = row.find_all("td")
                if len(cols) < 14: continue
                grade_str, crd_str, status_str = cols[-3].text.strip(), cols[-5].text.strip(), cols[-2].text.strip()
                code, name = cols[-7].text.strip(), cols[-6].text.strip()
                if crd_str.isdigit() and is_passed(grade_str, status_str):
                    passed_codes.add(code); passed_names.add(name)

            seen, plan_counted = set(), set()
            for row in course_table.find_all("tr")[1:]:
                cols = row.find_all("td")
                if len(cols) < 14: continue
                grade_str, crd_str, status_str = cols[-3].text.strip(), cols[-5].text.strip(), cols[-2].text.strip()
                sem, code, name, c_type, remark = cols[-8].text.strip(), cols[-7].text.strip(), cols[-6].text.strip(), cols[-4].text.strip(), cols[-1].text.strip()
                # 成績與課程計畫對照表 (SD0103)：「類別」欄跨列合併，多數列的儲存格比表頭少，
                # 所以所有欄位都從右邊數：-14 計畫學年期、-13 應修課碼、-12 應修課名、-11 應修學分、
                # -10 應修選別（例如 3-院必）、-9 空白分隔、-8 已修學年期 … -1 備註；-15 是領域名稱。
                req_type = cell(cols, -10)
                plan_period, plan_code, plan_name = cell(cols, -14), cell(cols, -13), cell(cols, -12)
                req_name = plan_name or cell(cols, -15) or name   # 體育、大學英文等的名稱寫在「領域名稱」欄

                if grade_str and (ps := rules_mod.parse_sem(sem)): sems_seen.append(ps)

                if crd_str.isdigit() and (code not in current_codes and name not in current_names):
                    if grade_str.isdigit() and int(grade_str) < 60: data["failed_courses"].append(f"[{sem}] {name} ({c_type}) - {grade_str}分")
                    elif any(x in grade_str for x in ["停修", "未通過"]): data["failed_courses"].append(f"[{sem}] {name} ({c_type}) - {grade_str}")

                if any(x in req_type for x in ["2-校必", "3-院必", "4-系必"]):
                    if code not in passed_codes and name not in passed_names and code not in current_codes and name not in current_names:
                        if is_athlete and "2-校必" in req_type and "體育" in req_name:
                            pc = cell(cols, -11)
                            pe_exempt[(plan_period, plan_code, req_name)] = (req_name, int(pc) if pc.isdigit() else 0)
                        elif req_name and req_name != "&nbsp;" and len(req_name.strip()) > 1:
                            data["missing_courses"].append((req_name, req_type.replace('2-', '').replace('3-', '').replace('4-', '')))

                plan_cat = next((v for k, v in PLAN_CATS.items() if k in req_type), None)
                if plan_cat and is_passed(grade_str, status_str):
                    # 規劃表的必修列：學分取選別欄左邊那格（規劃學分），讀不到才用成績單學分；
                    # 同一門規劃課程（含重修、重複列）只算一次
                    key = (plan_period, plan_code, req_name) if (plan_code or plan_name) else ("taken", sem, code)
                    seen.add(f"{sem}_{code}")   # 同一門課又出現在深化學程、微學程等區塊時，不能再被一般規則重複計入
                    if key in plan_counted: continue
                    plan_counted.add(key)
                    plan_crd = cell(cols, -11)
                    credit = int(plan_crd) if plan_crd.isdigit() else (int(crd_str) if crd_str.isdigit() else 0)
                    data["done"][plan_cat] += credit
                    continue

                if crd_str.isdigit() and is_passed(grade_str, status_str):
                    if f"{sem}_{code}" in seen: continue
                    seen.add(f"{sem}_{code}")
                    categorize_credit(data["done"], c_type, int(crd_str), remark, code, prefixes,
                                      data["other_courses"], name)
                    if "運動專項訓練" in name:
                        train_done += int(crd_str); train_courses.append(f"{name} {crd_str}學分（{sem}）")
                    elif "健康促進" in remark and ("通識" in c_type or c_type == "通"):
                        health_other.append(f"{name} {crd_str}學分（{sem}）")

    # 目前學期：以日期推算；若成績單已出現更晚的學期，則以其下一學期為準（降轉、延修也適用）
    if current_sem is None:
        current_sem = rules_mod.date_semester()
        if sems_seen and max(sems_seen) >= current_sem:
            current_sem = rules_mod.sem_add(max(sems_seen), 1)
    labels, remain = stage_labels(current_sem, cohort, years)

    exempt_credits = sum(c for _, c in pe_exempt.values())
    if is_athlete:
        # 運動績優生：免修體育（尚未修的體育列不列為應修）、通識只看運動專項訓練 8 學分，不套用領域數規定
        req["校必"] = max(0, req["校必"] - exempt_credits)
        ge = dict(ge, total=ATHLETE_GE_CREDITS, min_domains=0, must_have=[])
        req["通識_未分類"] = ATHLETE_GE_CREDITS

    for cat in ["校必", "院必", "系必"]:
        data["futu"][cat] = max(0, data["req"][cat] - data["done"][cat] - data["curr"][cat])

    domains_done = set(k.replace("通識_", "") for k, v in data["done"].items() if k.startswith("通識_") and v > 0 and k != "通識_未分類")
    domains_curr = set(k.replace("通識_", "") for k, v in data["curr"].items() if k.startswith("通識_") and v > 0 and k != "通識_未分類")
    all_domains = domains_done.union(domains_curr)
    missing_domains_count = max(0, ge["min_domains"] - len(all_domains))
    missing_must = [d for d in ge.get("must_have", []) if d not in all_domains]
    # 必修領域（智慧數位）尚未修習時，至少還要再修一個領域
    needed_domains = max(missing_domains_count, 1 if missing_must else 0)

    gen_done = sum(v for k, v in data["done"].items() if k.startswith("通識_"))
    gen_curr = sum(v for k, v in data["curr"].items() if k.startswith("通識_"))
    if is_athlete:   # 只計運動專項訓練的學分；其他通識學分視為超修（仍列入畢業學分，但不補足這 8 學分）
        gen_done, gen_curr = train_done, train_curr
    ge_credit_deficit = max(0, ge["total"] - gen_done - gen_curr)

    data["futu"]["通識_未分類"] = max(ge_credit_deficit, needed_domains * ge["credits_per_domain"])
    data["futu"]["選修"] = max(0, data["req"]["選修"] - data["done"]["選修"] - data["curr"]["選修"])
    data["futu"]["系選"] = max(0, data["req"]["系選"] - data["done"]["系選"] - data["curr"]["系選"])
    # 歷年不及格／停修／缺曠：以 SD0101 歷年成績為準（SD0103 計畫表看不到這些）；讀不到時退回 SD0103 抓到的零星紀錄
    hist = parse_history(html_hist) if html_hist else []
    data["history_source"] = "SD0101" if hist else "SD0103"
    if hist:
        fails = summarize_failures(hist, current_names)
        data["failed_detail"] = fails
        data["failed_courses"] = [failure_line(d) for d in fails]
    else:
        data["failed_detail"] = []
    data["missing_courses"] = list(set(data["missing_courses"]))
    data["other_courses"] = list(dict.fromkeys(data["other_courses"]))

    # 總學分（不含「其他」類，與先前畫面算法一致）；系選已含在選修內不重複加
    def total_of(stage):
        return sum(v for k, v in data[stage].items() if k not in ("系選", "非系選", "其他"))

    futu_total = sum(data["futu"][k] for k in ("校必", "院必", "系必", "選修", "通識_未分類"))
    last = rules_mod.last_semester(cohort, years)
    evaluation = evaluate(futu_total, bool(data["missing_courses"]), remain, last, rules["capacity"])

    data["labels"] = labels
    data["ge_notes"] = {"missing_must": missing_must, "min_domains": ge["min_domains"],
                        "credits": ge["total"], "must_have": ge.get("must_have", [])}
    data["athlete"] = {"enabled": is_athlete, "detected": detected, "manual": athlete is not None,
                       "required": ATHLETE_GE_CREDITS, "train_done": train_done, "train_curr": train_curr,
                       "train_courses": train_courses, "health_other": health_other,
                       "pe_exempt_credits": exempt_credits if is_athlete else 0,
                       "pe_exempt_courses": sorted({n for n, _ in pe_exempt.values()}) if is_athlete else []}
    data["curr_courses"] = curr_courses
    data["exempt_courses"] = [{"name": n, "type": "校必", "credit": c} for n, c in sorted(pe_exempt.values())] if is_athlete else []
    if is_athlete:
        unresolved = [d for d in data["failed_detail"] if not d["resolved"] and not d["in_progress"]]
        data["athlete"]["train_failed"] = [failure_line(d) for d in unresolved if "運動專項訓練" in d["name"]]
        data["athlete"]["pe_failed"] = [failure_line(d) for d in unresolved if "體育" in d["name"] and "運動專項訓練" not in d["name"]]

    data["summary"] = {
        "total_done_curr": total_of("done") + total_of("curr"),
        "futu_total": futu_total,
        "graduation_total": rules["graduation_total"],
        "other_credits": data["done"]["其他"] + data["curr"]["其他"],
        "current_sem": rules_mod.sem_str(current_sem),
        "last_sem": rules_mod.sem_str(last),
        "remaining_sems": [rules_mod.sem_str(s) for s in remain],
        "evaluation": evaluation,
    }
    hdr = parse_student_header(html_sd)
    data["student_class"] = hdr["class_label"]
    dept_note = ""
    if "進修" in hdr["class_label"]:
        dept_note = "這是進修部班級，本工具只支援日間學士班，計算結果不可採信。"
    elif rules.get("rules_missing"):
        dept_note = ""
    elif rules.get("dept_code", depts.DEFAULT_DEPT) != depts.DEFAULT_DEPT:
        dept_note = (f"「系選」是依課碼前兩碼（{'、'.join(prefixes)}）判斷，尚未用本系的真實資料驗證；"
                     "若與學校頁面不符，請以學校為準。")
    data["rules_meta"] = dict(rules_meta or {}, cohort=cohort, dept=rules.get("dept", ""),
                              dept_code=rules.get("dept_code", depts.DEFAULT_DEPT), dept_note=dept_note,
                              school_required_includes_ge=bool(rules.get("school_required_includes_ge")),
                              school_required_note=school_required_note)
    return data


# 校務系統網址；預設為真實網站，整合測試時用環境變數指向本機的模擬校務系統
SCHOOL_BASE_URL = os.environ.get("SCHOOL_BASE_URL", "https://ap.usc.edu.tw").rstrip("/")


class LoginError(RuntimeError):
    """登入失敗且不該再重試（帳密錯誤）或已達重試上限。"""


# 登入重試：驗證碼辨識不是 100%，錯了就重新辨識；但帳密錯誤絕不重試（避免帳號被鎖）
BROWSER_START_TIMEOUT = 90   # 秒；超過就回報，不讓畫面無限轉圈
MAX_LOGIN_ATTEMPTS = 30      # 驗證碼錯誤時最多重試幾次（防止無限迴圈）
MAX_UNKNOWN_FAILURES = 5     # 認不出失敗原因時最多重試幾次（可能是帳密錯，保守處理）

# 進度訊息：伺服器把它交給網頁輪詢顯示（單人本機使用，用模組變數即可）
PROGRESS = []


def progress(msg):
    print(msg)
    PROGRESS.append(msg)


def login_page_text(html, limit=160):
    """登入頁可見文字（供原因不明時寫進日誌，方便對照學校實際訊息）。"""
    text = BeautifulSoup(html or "", "lxml").get_text(" ", strip=True)
    return " ".join(text.split())[:limit]


async def wait_login_result(page, timeout=8.0, step=0.5):
    """點下登入後，等到網址離開 Login.aspx，或頁面出現可辨識的錯誤訊息才回傳；
    回傳 (登入成功與否, 失敗原因, 最後一次頁面 HTML)。學校回應有快有慢，固定 sleep 會在訊息出現前就判斷。"""
    waited, html, kind = 0.0, "", "unknown"
    while waited <= timeout:
        if "Login.aspx" not in page.url:
            return True, "", html
        try:
            html = await page.get_content()
        except Exception:
            html = ""
        kind = classify_login_failure(html)
        if kind == "logged_in":
            return True, "", html
        if kind != "unknown":
            return False, kind, html
        await asyncio.sleep(step); waited += step
    return False, "unknown", html


def classify_login_failure(html):
    """依登入頁上的錯誤訊息判斷失敗原因：'logged_in'（已登入）、'captcha'（驗證碼錯）、'credential'（帳號或密碼錯）、'unknown'。
    注意登入頁本身就有「驗證碼 Verification code」「密碼 Password」欄位標籤，所以只比對完整的錯誤句子。
    學校實際訊息：「登入帳號或密碼錯誤！」「※驗證碼輸入錯誤，請重新輸入！ Verification code incorrect.」"""
    text = BeautifulSoup(html or "", "lxml").get_text(" ", strip=True)
    flat = text.replace(" ", "").lower()
    # 已登入的首頁會顯示「目前使用者：姓名」。實測登入成功後網址仍可能含 Login.aspx，只看網址會把成功誤判成失敗
    if "目前使用者" in text and "verificationcode" not in flat:
        return "logged_in"
    # 帳密錯誤優先判斷（避免被標籤上的「驗證碼」字樣誤導成驗證碼錯誤，導致帳密錯還一直重試）
    if any(k in flat for k in ("帳號或密碼錯誤", "密碼錯誤", "密碼不正確", "密碼有誤", "查無此帳號", "帳號不存在", "帳號錯誤",
                               "invaliduserid", "incorrectpassword", "wrongpassword")):
        return "credential"
    if any(k in flat for k in ("驗證碼輸入錯誤", "驗證碼錯誤", "驗證碼不正確", "驗證碼有誤", "verificationcodeincorrect")):
        return "captcha"
    return "unknown"


class BrowserNotFound(RuntimeError):
    """本機沒有可用的 Chromium 系瀏覽器。"""


async def run_audit(student_id, password, is_eng, is_headless, cohort=None, refresh_rules=False, athlete=None, dept=None):
    import nodriver as uc   # 延後匯入：只有真的要登入校務系統時才需要，單元測試不必安裝
    import ddddocr
    PROGRESS.clear()
    progress(f"🚀 [LOG] 開始檢核: {student_id} (Headless: {is_headless})")

    # 規則：適用學年度與學系，優先順序＝手動選擇 > 學號推算；登入後還會用 SD0103 抬頭的「學習計畫適用學年度」校正
    year = cohort or rules_mod.cohort_from_student_id(student_id)
    id_dept = depts.dept_from_student_id(student_id)
    dept_code = depts.normalize(dept) or id_dept
    grp = depts.group_choices(student_id)
    if not dept_code and grp:
        names = "、".join(depts.name_of(c).replace(grp[0], "") for c in grp[1])
        raise NeedDept(f"{grp[0]}分組別開課（{names}），請在畫面「學系」欄選擇你的組別後再檢核")
    rules, rules_meta = rules_mod.resolve_rules(year, refresh=refresh_rules, dept=dept_code)
    print(f"📘 [LOG] 適用 {rules['year']} 學年度「{rules.get('dept','')}」規則（來源: {rules_meta['source']}）{rules_meta['warning']}")

    # 以 src/ 為基準定位 ocr_model（修正原本多出一層 src/src 的路徑錯誤）
    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    model_path = os.path.join(src_dir, "ocr_model", "custom.onnx")
    charset_path = os.path.join(src_dir, "ocr_model", "charsets.json")

    ocr = ddddocr.DdddOcr(det=False, ocr=False, import_onnx_path=model_path, charsets_path=charset_path, show_ad=False)

    found = find_browser()
    if not found:
        raise BrowserNotFound("找不到 Chrome 或 Edge 瀏覽器，請先安裝 Google Chrome（網頁上的「安裝 Chrome」按鈕可自動安裝）")
    print(f"🌐 [LOG] 使用瀏覽器: {found[0]} ({found[1]})")

    b_args = ['--lang=en-US'] if is_eng else ['--lang=zh-TW', '--accept-lang=zh-TW,zh']
    if runlog.is_admin():
        progress("⚠️ [LOG] 偵測到以「系統管理員」身分執行，Chrome 自動化可能啟動失敗或卡住；請關閉後改用一般方式（直接雙擊）開啟")
    try:
        browser = await asyncio.wait_for(uc.start(
            headless=is_headless,
            browser_executable_path=found[1],
            browser_args=[
                '--window-size=1920,1080',
                '--disable-gpu',
                '--no-sandbox',
                '--disable-dev-shm-usage'
            ] + b_args
        ), timeout=BROWSER_START_TIMEOUT)
    except asyncio.TimeoutError:
        raise RuntimeError(
            f"{BROWSER_START_TIMEOUT} 秒內無法啟動瀏覽器。請關閉所有 Chrome 視窗後重試，"
            "並確認不是用「系統管理員」身分執行；仍失敗時請取消勾選「後臺運行」再試。")

    try:
        page = await browser.get(SCHOOL_BASE_URL + '/STU1/Login.aspx')
        login_success = False
        unknown_fails = 0
        for attempt in range(1, MAX_LOGIN_ATTEMPTS + 1):
            progress(f"🔄 [LOG] 嘗試登入 (第 {attempt} 次)...")
            await asyncio.sleep(2)

            acc_input = await page.select('html > body > form > div:nth-of-type(3) > div > font > input:nth-of-type(1)')
            if not acc_input:
                if "Login.aspx" not in page.url: login_success = True; break
                else: await page.reload(); continue

            await acc_input.apply('function() { this.value = ""; }')
            await acc_input.send_keys(student_id)

            pw_input = await page.select('html > body > form > div:nth-of-type(3) > div > font > input:nth-of-type(2)')
            await pw_input.apply('function() { this.value = ""; }')
            await pw_input.send_keys(password)

            tmp_captcha = os.path.join(tempfile.gettempdir(), 'captcha_temp.png')
            await (await page.select('html > body > form > div:nth-of-type(3) > div > font > div:nth-of-type(2) > a > img')).save_screenshot(tmp_captcha)
            with open(tmp_captcha, 'rb') as f: img_bytes = f.read()
            os.remove(tmp_captcha)

            captcha_text = ocr.classification(img_bytes)
            progress(f"🎯 [LOG] AI 辨識驗證碼為: 【 {captcha_text} 】")

            cap_input = await page.select('html > body > form > div:nth-of-type(3) > div > font > div:nth-of-type(2) > input')
            await cap_input.apply('function() { this.value = ""; }')
            await cap_input.send_keys(captcha_text)

            await (await page.select('html > body > form > div:nth-of-type(3) > div > font > input:nth-of-type(3)')).click()
            await asyncio.sleep(1)

            ok, kind, last_html = await wait_login_result(page)
            if ok: login_success = True; break
            if kind == "credential":
                progress("❌ [LOG] 學校回報帳號或密碼錯誤，已停止重試（避免帳號被鎖）")
                raise LoginError("學校回報帳號或密碼錯誤，請確認後再試（為避免帳號被鎖，不會自動重試）")
            if kind == "captcha":
                progress(f"⚠️ [LOG] 驗證碼錯誤，重新辨識中…（第 {attempt} 次失敗）")
            else:
                unknown_fails += 1
                progress(f"⚠️ [LOG] 登入沒成功（原因不明，第 {unknown_fails}/{MAX_UNKNOWN_FAILURES} 次），重試中…")
                progress(f"   頁面文字：{login_page_text(last_html)}")
                if unknown_fails >= MAX_UNKNOWN_FAILURES:
                    raise LoginError("連續登入失敗且原因不明，可能是帳號或密碼錯誤，已停止重試")
            await page.reload()

        if not login_success:
            progress("❌ [LOG] 登入失敗")
            raise LoginError(f"驗證碼連續錯誤 {MAX_LOGIN_ATTEMPTS} 次仍無法登入，請稍後再試")

        print("🚀 [LOG] 準備擷取資料...")
        html_sd0103, html_sc0106 = "", ""

        if (menu_grades := await page.select("html > body > nav > div:nth-of-type(2) > ul > li:nth-of-type(4) > a")):
            await menu_grades.click()
            await asyncio.sleep(1)
            if (target_grades := await page.select('a[href="/STU1/STU1/SD0103.aspx"]')):
                await target_grades.click()
                await asyncio.sleep(2)
                html_sd0103 = await page.get_content()

        if (menu_course := await page.select("html > body > nav > div:nth-of-type(2) > ul > li:nth-of-type(2) > a")):
            await menu_course.click()
            await asyncio.sleep(1)
            if (target_schedule := await page.select('a[href="/STU1/STU1/SC0106.aspx"]')):
                await target_schedule.click()
                await asyncio.sleep(2)
                html_sc0106 = await page.get_content()

        # 歷年成績查詢 SD0101：計畫表（SD0103）看不到不及格、停修、缺曠，要從這頁補
        html_sd0101 = ""
        try:
            if (menu_grades := await page.select("html > body > nav > div:nth-of-type(2) > ul > li:nth-of-type(4) > a")):
                await menu_grades.click()
                await asyncio.sleep(1)
                if (target_hist := await page.select('a[href="/STU1/STU1/SD0101.aspx"]')):
                    await target_hist.click()
                    await asyncio.sleep(2)
                else:
                    await page.get(SCHOOL_BASE_URL + "/STU1/STU1/SD0101.aspx")
                    await asyncio.sleep(2)
                html_sd0101 = await page.get_content()
                if not parse_history(html_sd0101):
                    progress("⚠️ [LOG] 歷年成績頁(SD0101)讀不到課程列，歷年不及格清單可能不完整")
        except Exception as e:
            progress(f"⚠️ [LOG] 無法讀取歷年成績(SD0101)：{type(e).__name__}，歷年不及格清單僅依計畫表")

        # 用 SD0103 抬頭校正規則（轉學、降轉者的「學習計畫適用學年度」不一定等於學號的入學年度）
        hdr = parse_student_header(html_sd0103)
        final_dept = depts.normalize(dept) or hdr["dept_code"] or id_dept
        if not final_dept:
            browser.stop()
            raise NeedDept("無法判斷你是哪個學系，請在畫面「學系」欄選擇後再檢核")
        want_year = cohort or hdr["plan_year"] or year
        if (want_year, final_dept) != (rules["year"], rules.get("dept_code")):
            progress(f"🔁 [LOG] 依成績頁抬頭改用 {want_year} 學年度「{depts.name_of(final_dept)}」規則")
            rules, rules_meta = rules_mod.resolve_rules(want_year, refresh=refresh_rules, dept=final_dept)

        print("✅ [LOG] 資料擷取完畢！進行學分運算...")
        browser.stop()
        return analyze_html(html_sd0103, html_sc0106, rules=rules, rules_meta=rules_meta, athlete=athlete, html_hist=html_sd0101)

    except Exception as e:
        print(f"❌ [LOG] 發生嚴重錯誤: {e}")
        try: browser.stop()
        except: pass
        raise e
