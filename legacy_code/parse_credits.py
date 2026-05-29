from bs4 import BeautifulSoup
import os

def get_empty_summary():
    """初始化學分統計字典，包含通識八大領域與系選分離"""
    return {
        "校必": 0,
        "通識_人文思維": 0, "通識_美學涵養": 0, "通識_公民社會": 0, "通識_全球視野": 0,
        "通識_自然科學": 0, "通識_智慧數位": 0, "通識_健康促進": 0, "通識_外語學用": 0, 
        "通識_未分類": 0,
        "院必": 0, "系必": 0, "選修": 0, "系選": 0, "非系選": 0, "其他": 0
    }

def get_total_credits(summary_dict):
    """計算真實總學分 (避免將 '系選' 重複加總到 '選修' 中)"""
    base_keys = [
        "校必", "院必", "系必", "選修", "其他", 
        "通識_人文思維", "通識_美學涵養", "通識_公民社會", "通識_全球視野",
        "通識_自然科學", "通識_智慧數位", "通識_健康促進", "通識_外語學用", "通識_未分類"
    ]
    return sum(summary_dict[k] for k in base_keys)

def categorize_credit(summary_dict, c_type, crd, remark, course_code):
    """根據選別與備註，將學分精準分類入字典"""
    if "校必" in c_type or c_type == "校": 
        summary_dict["校必"] += crd
    elif "院必" in c_type or c_type == "院": 
        summary_dict["院必"] += crd
    elif "系必" in c_type or "必修" in c_type or c_type == "必": 
        summary_dict["系必"] += crd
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
        # 💡 自動判定本系選修：實踐資管系課碼通常以 28 或 ITM 開頭
        if course_code.startswith("28") or course_code.startswith("ITM"):
            summary_dict["系選"] += crd
        else:
            summary_dict["非系選"] += crd
    else: 
        summary_dict["其他"] += crd

def print_summary_table(title, summary_dict, show_all=False):
    """列印獨立的統計表格"""
    print(f"\n【 {title} 】")
    print("-" * 35)
    print(f"{'學分類別':<12} | {'學分數':<5}")
    print("-" * 35)
    
    for key, val in summary_dict.items():
        # 為了版面乾淨，隱藏系選/非系選的細部拆解，留在步驟三統一展示
        if key in ["系選", "非系選"]: continue 
        if val > 0 or show_all:
            print(f"👉 {key:<10} | {val:>3} 學分")
            
    print("-" * 35)
    if not show_all:
        total = get_total_credits(summary_dict)
        print(f"🔥 此階段總計 : {total:>3} 學分\n")

def check_passing_grade(grade_str):
    """判斷成績是否為及格或抵免"""
    valid_text = ["抵免", "通過", "及格", "抵", "免修", "免"]
    if grade_str.isdigit() and int(grade_str) >= 60:
        return True
    if any(text in grade_str for text in valid_text):
        return True
    return False

def parse_student_credits():
    if not os.path.exists("sd0103.html"):
        print("❌ 找不到檔案 sd0103.html，請先執行爬蟲抓取成績！")
        return

    with open("sd0103.html", "r", encoding="utf-8") as f:
        soup_sd = BeautifulSoup(f.read(), "lxml")

    # ==========================================
    # 🎯 步驟一：解析 SD0103 獲取畢業四大門檻
    # ==========================================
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
    else:
        print("⚠️ 找不到門檻表格 (GridView3)")

    # ==========================================
    # 🎯 步驟二：必修學分檢核 (設定標準與各階段解析)
    # ==========================================
    print("\n" + "=" * 60)
    print("【 步驟二_必修學分與通識檢核 】")
    print("-" * 60)
    required_summary = get_empty_summary()
    required_summary["校必"] = 18
    required_summary["通識_未分類"] = 10 
    required_summary["院必"] = 21
    required_summary["系必"] = 41
    required_summary["選修"] = 38
    required_summary["系選"] = 15 # 本系選修低標
    print_summary_table("📌 應修標準 (依112新制)", required_summary, show_all=True)
    print(" (註: 通識總需 10 學分，須跨 4 領域，且須含智慧數位 1 門)")

    # --- 解析 SD0103 (已完成) ---
    summary_completed = get_empty_summary()
    seen_courses = set()
    course_table = soup_sd.find("table", id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1")
    if course_table:
        for row in course_table.find_all("tr")[1:]:
            cols = row.find_all("td")
            if len(cols) < 14: continue 
            
            grade_str = cols[-3].text.strip()
            credits_str = cols[-5].text.strip()
            if credits_str.isdigit() and check_passing_grade(grade_str):
                semester, code = cols[-8].text.strip(), cols[-7].text.strip()
                course_type, remark = cols[-4].text.strip(), cols[-1].text.strip()
                
                unique_key = f"{semester}_{code}"
                if unique_key in seen_courses: continue
                seen_courses.add(unique_key)
                
                categorize_credit(summary_completed, course_type, int(credits_str), remark, code)

    # --- 解析 SC0106 (修習中) ---
    summary_current = get_empty_summary()
    if os.path.exists("sc0106.html"):
        with open("sc0106.html", "r", encoding="utf-8") as f:
            soup_sc = BeautifulSoup(f.read(), "lxml")
            
        current_table = soup_sc.find("table", id="ContentPlaceHolder1_ContentPlaceHolder1_GridView1")
        if current_table:
            for row in current_table.find_all("tr")[1:]:
                cols = row.find_all("td")
                if len(cols) < 12: continue
                
                c_type, crd_str, remark = cols[1].text.strip(), cols[5].text.strip(), cols[11].text.strip()
                # 從超連結中解析課碼 (SC0106 課碼包在 a 標籤 href 或是前方的文字中，用簡易判斷)
                code_raw = cols[2].text.strip() 
                
                crd = int(crd_str) if crd_str.isdigit() else 0
                categorize_credit(summary_current, c_type, crd, remark, code_raw)

    # --- 數學核算 (尚待修習) ---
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

    # ==========================================
    # 🎯 步驟三：選修學分檢核
    # ==========================================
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

    # ==========================================
    # 🎯 步驟四：其他身分
    # ==========================================
    print("\n" + "=" * 60)
    print("【 步驟四_其他身分 】")
    print("-" * 60)
    print("👉 無 ， 有: 雙主修、輔系，另依據應修科目檢核")

    # ==========================================
    # 🎯 總結：畢業條件的評估
    # ==========================================
    total_114_2_end = get_total_credits(summary_completed) + get_total_credits(summary_current)
    total_future = get_total_credits(summary_future)
    
    # 💡 AI 自動評估邏輯：大四 (115學年) 一年修完 45 學分以內算合理範圍
    eval_1, eval_2, eval_3 = "[ ]", "[ ]", "[ ]"
    if total_future <= 45:
        eval_1 = "[V]"
    elif total_future <= 55:
        eval_2 = "[V]"
    else:
        eval_3 = "[V]"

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

if __name__ == "__main__":
    parse_student_credits()