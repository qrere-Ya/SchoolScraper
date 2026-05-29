import os
import asyncio
import tempfile
import nodriver as uc
import ddddocr
from bs4 import BeautifulSoup

def get_empty_summary():
    return {
        "校必": 0, "通識_自然科學": 0, "通識_人文思維": 0, "通識_美學涵養": 0, "通識_公民社會": 0,
        "通識_全球視野": 0, "通識_智慧數位": 0, "通識_外語學用": 0, "通識_健康促進": 0,
        "通識_未分類": 0, "院必": 0, "系必": 0, "選修": 0, "系選": 0, "非系選": 0, "其他": 0
    }

def categorize_credit(summary_dict, c_type, crd, remark, course_code):
    if "校必" in c_type or c_type == "校": summary_dict["校必"] += crd
    elif "院必" in c_type or c_type == "院": summary_dict["院必"] += crd
    elif "系必" in c_type or "必修" in c_type or c_type == "必": summary_dict["系必"] += crd
    elif "通識" in c_type or c_type == "通":
        if "自然科學" in remark: summary_dict["通識_自然科學"] += crd
        elif "人文思維" in remark: summary_dict["通識_人文思維"] += crd
        elif "美學涵養" in remark: summary_dict["通識_美學涵養"] += crd
        elif "公民社會" in remark: summary_dict["通識_公民社會"] += crd
        elif "全球視野" in remark: summary_dict["通識_全球視野"] += crd
        elif "智慧數位" in remark: summary_dict["通識_智慧數位"] += crd
        elif "外語學用" in remark: summary_dict["通識_外語學用"] += crd
        elif "健康促進" in remark: summary_dict["通識_健康促進"] += crd
        else: summary_dict["通識_未分類"] += crd
    elif "選修" in c_type or c_type == "選":
        summary_dict["選修"] += crd
        if course_code.startswith("28") or course_code.startswith("ITM"): summary_dict["系選"] += crd
        else: summary_dict["非系選"] += crd
    else: summary_dict["其他"] += crd

def check_passing_grade(grade_str):
    valid_text = ["抵免", "通過", "及格", "抵", "免修", "免"]
    if grade_str.isdigit() and int(grade_str) >= 60: return True
    if any(text in grade_str for text in valid_text): return True
    return False

def analyze_html(html_sd, html_sc):
    req = get_empty_summary()
    req.update({"校必": 18, "通識_未分類": 10, "院必": 21, "系必": 41, "選修": 38, "系選": 15})
    data = {
        "step1": {"cht": "未取得", "eng": "未取得", "phy": "未取得", "dep": "未取得"},
        "req": req, "done": get_empty_summary(), "curr": get_empty_summary(), "futu": get_empty_summary(),
        "failed_courses": [], "missing_courses": []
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
                current_codes.add(code_raw); current_names.add(name_raw)
                crd = int(crd_str) if crd_str.isdigit() else 0
                categorize_credit(data["curr"], c_type, crd, remark, code_raw)

    if not html_sd: return data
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
            grade_str, crd_str = cols[-3].text.strip(), cols[-5].text.strip()
            code, name = cols[-7].text.strip(), cols[-6].text.strip()
            if crd_str.isdigit() and check_passing_grade(grade_str):
                passed_codes.add(code); passed_names.add(name)

    if course_table:
        seen = set()
        for row in course_table.find_all("tr")[1:]:
            cols = row.find_all("td")
            if len(cols) < 14: continue
            grade_str, crd_str = cols[-3].text.strip(), cols[-5].text.strip()
            sem, code, name, c_type, remark = cols[-8].text.strip(), cols[-7].text.strip(), cols[-6].text.strip(), cols[-4].text.strip(), cols[-1].text.strip()
            req_type = cols[-10].text.strip()
            req_name = cols[4].text.strip() if cols[4].text.strip() else name

            if crd_str.isdigit() and (code not in current_codes and name not in current_names):
                if grade_str.isdigit() and int(grade_str) < 60: data["failed_courses"].append(f"[{sem}] {name} ({c_type}) - {grade_str}分")
                elif any(x in grade_str for x in ["停修", "未通過"]): data["failed_courses"].append(f"[{sem}] {name} ({c_type}) - {grade_str}")

            if any(x in req_type for x in ["2-校必", "3-院必", "4-系必"]):
                if code not in passed_codes and name not in passed_names and code not in current_codes and name not in current_names:
                    if req_name and req_name != "&nbsp;" and len(req_name.strip()) > 1:
                        data["missing_courses"].append((req_name, req_type.replace('2-', '').replace('3-', '').replace('4-', '')))

            if crd_str.isdigit() and check_passing_grade(grade_str):
                if f"{sem}_{code}" in seen: continue
                seen.add(f"{sem}_{code}")
                categorize_credit(data["done"], c_type, int(crd_str), remark, code)

    for cat in ["校必", "院必", "系必"]:
        data["futu"][cat] = max(0, data["req"][cat] - data["done"][cat] - data["curr"][cat])

    domains_done = set(k.replace("通識_", "") for k, v in data["done"].items() if k.startswith("通識_") and v > 0 and k != "通識_未分類")
    domains_curr = set(k.replace("通識_", "") for k, v in data["curr"].items() if k.startswith("通識_") and v > 0 and k != "通識_未分類")
    all_domains = domains_done.union(domains_curr)
    missing_domains_count = max(0, 4 - len(all_domains))

    gen_done = sum(v for k, v in data["done"].items() if k.startswith("通識_"))
    gen_curr = sum(v for k, v in data["curr"].items() if k.startswith("通識_"))
    ge_credit_deficit = max(0, data["req"]["通識_未分類"] - gen_done - gen_curr)

    data["futu"]["通識_未分類"] = max(ge_credit_deficit, missing_domains_count * 2)
    data["futu"]["選修"] = max(0, data["req"]["選修"] - data["done"]["選修"] - data["curr"]["選修"])
    data["futu"]["系選"] = max(0, data["req"]["系選"] - data["done"]["系選"] - data["curr"]["系選"])
    data["missing_courses"] = list(set(data["missing_courses"]))
    return data

async def run_audit(student_id, password, is_eng, is_headless):
    print(f"🚀 [LOG] 開始檢核: {student_id} (Headless: {is_headless})")

    # 使用相對路徑定位到 src/ocr_model
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    model_path = os.path.join(base_dir, "src", "ocr_model", "custom.onnx")
    charset_path = os.path.join(base_dir, "src", "ocr_model", "charsets.json")

    ocr = ddddocr.DdddOcr(det=False, ocr=False, import_onnx_path=model_path, charsets_path=charset_path, show_ad=False)

    b_args = ['--lang=en-US'] if is_eng else ['--lang=zh-TW', '--accept-lang=zh-TW,zh']
    browser = await uc.start(
        headless=is_headless,
        browser_args=[
            '--window-size=1920,1080',
            '--disable-gpu',
            '--no-sandbox',
            '--disable-dev-shm-usage'
        ] + b_args
    )

    try:
        page = await browser.get('https://ap.usc.edu.tw/STU1/Login.aspx')
        login_success = False
        for attempt in range(3):
            print(f"🔄 [LOG] 嘗試登入 (第 {attempt + 1}/3 次)...")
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
            print(f"🎯 [LOG] AI 辨識驗證碼為: 【 {captcha_text} 】")

            cap_input = await page.select('html > body > form > div:nth-of-type(3) > div > font > div:nth-of-type(2) > input')
            await cap_input.apply('function() { this.value = ""; }')
            await cap_input.send_keys(captcha_text)

            await (await page.select('html > body > form > div:nth-of-type(3) > div > font > input:nth-of-type(3)')).click()
            await asyncio.sleep(3)

            if "Login.aspx" not in page.url: login_success = True; break
            else: await page.reload()

        if not login_success:
            print("❌ [LOG] 登入失敗")
            return None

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

        print("✅ [LOG] 資料擷取完畢！進行學分運算...")
        browser.stop()
        return analyze_html(html_sd0103, html_sc0106)

    except Exception as e:
        print(f"❌ [LOG] 發生嚴重錯誤: {e}")
        try: browser.stop()
        except: pass
        raise e
