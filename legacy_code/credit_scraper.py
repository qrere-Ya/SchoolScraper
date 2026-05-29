import asyncio
import nodriver as uc
import ddddocr
import os
import sys
from bs4 import BeautifulSoup

# 🔴 請在這裡填入你的實踐大學帳號與密碼
STUDENT_ID = "A112280042"
PASSWORD = "Auo0008250000"

# ==========================================
# 📊 解析模組：學分核算與報表生成 (無痕記憶體版)
# ==========================================
def get_empty_summary():
    return {
        "校必": 0, "通識_人文思維": 0, "通識_美學涵養": 0, "通識_公民社會": 0, "通識_全球視野": 0,
        "通識_自然科學": 0, "通識_智慧數位": 0, "通識_健康促進": 0, "通識_外語學用": 0, 
        "通識_未分類": 0, "院必": 0, "系必": 0, "選修": 0, "系選": 0, "非系選": 0, "其他": 0
    }

def get_total_credits(summary_dict):
    base_keys = [
        "校必", "院必", "系必", "選修", "其他", 
        "通識_人文思維", "通識_美學涵養", "通識_公民社會", "通識_全球視野",
        "通識_自然科學", "通識_智慧數位", "通識_健康促進", "通識_外語學用", "通識_未分類"
    ]
    return sum(summary_dict[k] for k in base_keys)

def categorize_credit(summary_dict, c_type, crd, remark, course_code):
    if "校必" in c_type or c_type == "校": summary_dict["校必"] += crd
    elif "院必" in c_type or c_type == "院": summary_dict["院必"] += crd
    elif "系必" in c_type or "必修" in c_type or c_type == "必": summary_dict["系必"] += crd
    elif "通識" in c_type or c_type == "通":
        if "人文思維" in remark: summary_dict["通識_人文思維"] += crd
        elif "美學涵養" in remark: summary_dict["通識_美學涵養"] += crd
        elif "公民社會" in remark: summary_dict["通識_公民社會"] += crd
        elif "全球視野" in remark: summary_dict["通識_全球視野"] += crd
        elif "自然科學" in remark: summary_dict["通識_自然科學"] += crd
        elif "智慧數位" in remark: summary_dict["通識_智慧數位"] += crd
        elif "健康促進" in remark: summary_dict["通識_健康促進"] += crd
        elif "外語學用" in remark: summary_dict["通識_外語學用"] += crd
        else: summary_dict["通識_未分類"] += crd
    elif "選修" in c_type or c_type == "選": 
        summary_dict["選修"] += crd
        if course_code.startswith("28") or course_code.startswith("ITM"):
            summary_dict["系選"] += crd
        else:
            summary_dict["非系選"] += crd
    else: summary_dict["其他"] += crd

def print_summary_table(title, summary_dict, show_all=False):
    print(f"\n【 {title} 】")
    print("-" * 35)
    print(f"{'學分類別':<12} | {'學分數':<5}")
    print("-" * 35)
    for key, val in summary_dict.items():
        if key in ["系選", "非系選"]: continue 
        if val > 0 or show_all:
            print(f"👉 {key:<10} | {val:>3} 學分")
    print("-" * 35)
    if not show_all:
        total = get_total_credits(summary_dict)
        print(f"🔥 此階段總計 : {total:>3} 學分\n")

def check_passing_grade(grade_str):
    valid_text = ["抵免", "通過", "及格", "抵", "免修", "免"]
    if grade_str.isdigit() and int(grade_str) >= 60: return True
    if any(text in grade_str for text in valid_text): return True
    return False

def analyze_and_print_report(html_sd, html_sc):
    print("\n\n" + "🌟" * 30)
    print("開始生成畢業自我檢核報表...")
    print("🌟" * 30)
    
    if not html_sd:
        print("❌ 無法取得 SD0103 網頁資料")
        return

    # 直接從記憶體解析，不再讀取硬碟檔案
    soup_sd = BeautifulSoup(html_sd, "lxml")

    # --- 步驟一 ---
    print("\n" + "=" * 60)
    print("【 步驟一_畢業門檻通過情形 】")
    print("-" * 60)
    threshold_table = soup_sd.find("table", id="ContentPlaceHolder1_ContentPlaceHolder1_GridView3")
    if threshold_table:
        rows = threshold_table.find_all("tr")
        if len(rows) >= 2:
            headers = [th.text.strip() for th in rows[0].find_all("th")]
            statuses = [td.text.strip() for td in rows[1].find_all("td")]
            for header, status in zip(headers, statuses):
                icon = "✅" if "通過" in status and "未通過" not in status else "❌"
                print(f"{icon} {header}: {status}")

    # --- 步驟二 ---
    print("\n" + "=" * 60)
    print("【 步驟二_必修學分與通識檢核 】")
    print("-" * 60)
    required_summary = get_empty_summary()
    required_summary["校必"] = 18
    required_summary["通識_未分類"] = 10 
    required_summary["院必"] = 21
    required_summary["系必"] = 41
    required_summary["選修"] = 38
    required_summary["系選"] = 15 
    print_summary_table("📌 應修標準 (依112新制)", required_summary, show_all=True)

    summary_completed = get_empty_summary()
    seen_courses = set()
    course_table = soup_sd.find("table", id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1")
    if course_table:
        for row in course_table.find_all("tr")[1:]:
            cols = row.find_all("td")
            if len(cols) < 14: continue 
            grade_str, credits_str = cols[-3].text.strip(), cols[-5].text.strip()
            if credits_str.isdigit() and check_passing_grade(grade_str):
                semester, code = cols[-8].text.strip(), cols[-7].text.strip()
                course_type, remark = cols[-4].text.strip(), cols[-1].text.strip()
                unique_key = f"{semester}_{code}"
                if unique_key in seen_courses: continue
                seen_courses.add(unique_key)
                categorize_credit(summary_completed, course_type, int(credits_str), remark, code)

    summary_current = get_empty_summary()
    if html_sc:
        soup_sc = BeautifulSoup(html_sc, "lxml")
        current_table = soup_sc.find("table", id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1")
        if current_table:
            for row in current_table.find_all("tr")[1:]:
                cols = row.find_all("td")
                if len(cols) < 12: continue
                c_type, crd_str, remark = cols[1].text.strip(), cols[5].text.strip(), cols[11].text.strip()
                code_raw = cols[2].text.strip() 
                crd = int(crd_str) if crd_str.isdigit() else 0
                categorize_credit(summary_current, c_type, crd, remark, code_raw)

    summary_future = get_empty_summary()
    for cat in ["校必", "院必", "系必", "選修", "系選"]:
        rem = required_summary[cat] - summary_completed[cat] - summary_current[cat]
        summary_future[cat] = max(0, rem)

    gen_ed_completed = sum(val for key, val in summary_completed.items() if key.startswith("通識_"))
    gen_ed_current = sum(val for key, val in summary_current.items() if key.startswith("通識_"))
    gen_ed_remaining = max(0, required_summary["通識_未分類"] - gen_ed_completed - gen_ed_current)
    if gen_ed_remaining > 0:
        summary_future["通識_未分類"] = gen_ed_remaining

    print_summary_table("🟢 已完成 (114-1以前)", summary_completed)
    print_summary_table("🏃 修習中 (114-2 課表)", summary_current)
    print_summary_table("⏳ 尚待修習 (115-1及115-2)", summary_future)

    # --- 步驟三 ---
    print("\n" + "=" * 60)
    print("【 步驟三_選修學分檢核 】")
    print("(本系專業選修 + 非本系專業選修 = 選修總學分數)")
    print("-" * 60)
    print(f"{'階段類別':<18} | {'本系專業選修(系選)':<18} | {'選修總學分數(總選修)':<18}")
    print("-" * 60)
    print(f"一. 最低應修           | {required_summary['系選']:<18} | {required_summary['選修']:<18}")
    print(f"二. 已完成(114-1以前)  | {summary_completed['系選']:<18} | {summary_completed['選修']:<18}")
    print(f"三. 修習中(114-2)      | {summary_current['系選']:<18} | {summary_current['選修']:<18}")
    print(f"四. 尚待修習(115-1/2)  | {summary_future['系選']:<18} | {summary_future['選修']:<18}")

    # --- 步驟四 ---
    print("\n" + "=" * 60)
    print("【 步驟四_其他身分 】")
    print("-" * 60)
    print("👉 [V] 無     [ ] 有: 雙主修、輔系，另依據應修科目檢核")
    print("   (⚠️ 註：本系統目前無法自動判別雙主修或輔系身分，請使用者自行確認與勾選！)")

    # --- 總結 ---
    total_114_2_end = get_total_credits(summary_completed) + get_total_credits(summary_current)
    total_future = get_total_credits(summary_future)
    
    eval_1, eval_2, eval_3 = "[ ]", "[ ]", "[ ]"
    if total_future <= 45: eval_1 = "[V]"
    elif total_future <= 55: eval_2 = "[V]"
    else: eval_3 = "[V]"

    print("\n" + "=" * 60)
    print("【 總結_畢業條件的評估 】")
    print("-" * 60)
    print(f"📌 本學期(114-2)結束 預計取得的總學分數: {total_114_2_end} 學分\n")
    print("🎓 畢業情況評估:")
    print(f"  {eval_1} 1. 大四下學期可修完總畢業學分數")
    print(f"  {eval_2} 2. 預計大四下暑修後可畢業")
    print(f"  {eval_3} 3. 延修")
    print("\n\n✍️ 學生簽名: ______________________")
    print("=" * 60 + "\n")


# ==========================================
# 🤖 爬蟲模組：自動登入與無痕抓取 (保持視窗顯示)
# ==========================================
async def main():
    print("🧠 載入實踐專屬最強 OCR 大腦...")
    model_path = os.path.join("ocr_model", "custom.onnx")
    charset_path = os.path.join("ocr_model", "charsets.json")
    
    ocr = ddddocr.DdddOcr(det=False, ocr=False, import_onnx_path=model_path, charsets_path=charset_path, show_ad=False)
    
    print("🌐 啟動無頭瀏覽器 (預設顯示視窗，方便監控)...")
    browser = await uc.start(browser_args=['--lang=zh-TW', '--accept-lang=zh-TW,zh'])
    page = await browser.get('https://ap.usc.edu.tw/STU1/Login.aspx')
    
    login_success = False
    for attempt in range(3):
        print(f"\n🔄 嘗試登入 (第 {attempt + 1}/3 次)...")
        await asyncio.sleep(2) 
        
        acc_input = await page.select('html > body > form > div:nth-of-type(3) > div > font > input:nth-of-type(1)')
        if not acc_input:
            if "Login.aspx" not in page.url:
                login_success = True
                break
            else:
                await page.reload()
                continue
                
        await acc_input.send_keys(STUDENT_ID)
        
        pw_input = await page.select('html > body > form > div:nth-of-type(3) > div > font > input:nth-of-type(2)')
        await pw_input.send_keys(PASSWORD)
        
        captcha_img = await page.select('html > body > form > div:nth-of-type(3) > div > font > div:nth-of-type(2) > a > img')
        await captcha_img.save_screenshot('captcha_login.png')
        
        with open('captcha_login.png', 'rb') as f:
            captcha_text = ocr.classification(f.read())
        print(f"🎯 AI 瞬間辨識驗證碼為: 【 {captcha_text} 】")
        
        captcha_input = await page.select('html > body > form > div:nth-of-type(3) > div > font > div:nth-of-type(2) > input')
        await captcha_input.send_keys(captcha_text)
        
        login_btn = await page.select('html > body > form > div:nth-of-type(3) > div > font > input:nth-of-type(3)')
        await login_btn.click()
        
        print("⏳ 等待系統驗證...")
        await asyncio.sleep(3) 
        
        if "Login.aspx" not in page.url:
            print("✅ 登入成功！突破大門！")
            login_success = True
            print("⏳ 停頓 1 秒，等待首頁 UI 完全載入...")
            await asyncio.sleep(1) 
            break
        else:
            print("⚠️ 登入失敗，準備重新整理...")
            await page.reload()
            
    if not login_success:
        print("❌ 連續 3 次登入失敗，程式結束。")
        browser.stop()
        return

    print("\n🚀 準備導航至目標頁面抓取資料...")
    html_sd0103 = ""
    html_sc0106 = ""
            
    # 【目標一： SD0103-成績與課程計畫對照查詢 (中文版) 】
    print("\n👉 點擊展開「成績資訊」選單...")
    menu_grades = await page.select("html > body > nav > div:nth-of-type(2) > ul > li:nth-of-type(4) > a")
    if menu_grades:
        await menu_grades.click()
        await asyncio.sleep(1.5) 
        
        print("👉 精準點擊中文版「SD0103」...")
        target_grades = await page.select('a[href="/STU1/STU1/SD0103.aspx"]') 
        if target_grades:
            await target_grades.click()
            await asyncio.sleep(3)
            print("🎉 成功跳轉至 【 SD0103-成績與課程計畫對照查詢 (中文版) 】")
            
            # 💡 改為將 HTML 存在記憶體變數中，不寫入硬碟
            html_sd0103 = await page.get_content()
            print("📄 成功在背景擷取 SD0103 網頁資料！(不存檔)")

    # 【目標二： SC0106-個人課表查詢 (中文版) 】
    print("\n👉 點擊展開「課程資訊」選單...")
    menu_course = await page.select("html > body > nav > div:nth-of-type(2) > ul > li:nth-of-type(2) > a")
    if menu_course:
        await menu_course.click()
        await asyncio.sleep(1.5) 
        
        print("👉 精準點擊中文版「SC0106」...")
        target_schedule = await page.select('a[href="/STU1/STU1/SC0106.aspx"]') 
        if target_schedule:
            await target_schedule.click()
            await asyncio.sleep(3)
            print("🎉 成功跳轉至 【 SC0106-個人課表查詢 (中文版) 】")
            
            # 💡 改為將 HTML 存在記憶體變數中，不寫入硬碟
            html_sc0106 = await page.get_content()
            print("📄 成功在背景擷取 SC0106 網頁資料！(不存檔)")

    print("\n✅ 網頁資料抓取完畢！準備關閉瀏覽器並進行學分分析...")
    # 稍微等一下讓使用者看清楚網頁最後的畫面
    await asyncio.sleep(2)
    browser.stop()
    
    # 執行最終報表分析，直接傳遞記憶體內的 HTML 字串
    analyze_and_print_report(html_sd0103, html_sc0106)

if __name__ == "__main__":
    # 🤫 隱藏 Windows 環境下 asyncio 關閉瀏覽器時的無害報錯
    if sys.platform == "win32":
        import asyncio.proactor_events
        def silence_event_loop_closed(func):
            def wrapper(self, *args, **kwargs):
                try:
                    return func(self, *args, **kwargs)
                except RuntimeError as e:
                    if str(e) != 'Event loop is closed':
                        raise
            return wrapper
        asyncio.proactor_events._ProactorBasePipeTransport.__del__ = silence_event_loop_closed(asyncio.proactor_events._ProactorBasePipeTransport.__del__)

    asyncio.run(main())