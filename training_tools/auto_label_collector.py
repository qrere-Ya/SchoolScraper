import asyncio
import nodriver as uc
import ddddocr
import os

# 🔴 請在這裡填入你的實踐大學帳號與密碼
STUDENT_ID = "A112280042"
PASSWORD = "Auo0008250000"

async def main():
    print("🧠 載入實踐專屬最強 OCR 大腦...")
    model_path = os.path.join("ocr_model", "custom.onnx")
    charset_path = os.path.join("ocr_model", "charsets.json")
    
    ocr = ddddocr.DdddOcr(
        det=False, 
        ocr=False, 
        import_onnx_path=model_path, 
        charsets_path=charset_path,
        show_ad=False
    )
    
    print("🌐 啟動無頭瀏覽器 (強制切換為繁體中文 zh-TW)...")
    # 👉 加入 browser_args，強制告訴伺服器我們是要看繁體中文版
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

    # ================= 進入系統，開始導航 =================
    print("\n🚀 準備導航至目標頁面...")
    
    # 【目標一： SB0107-畢業門檻與離校手續 】
    print("👉 點擊展開「學籍資訊」選單...")
    menu_student = await page.select("html > body > nav > div:nth-of-type(2) > ul > li:nth-of-type(1) > a")
    if menu_student:
        await menu_student.click()
        await asyncio.sleep(1.5) 
        
        # 👉 更新為最精準的中文名稱
        print("👉 尋找並點擊「SB0107-畢業門檻與離校手續」...")
        target_grad = await page.find("SB0107-畢業門檻與離校手續") 
        if target_grad:
            await target_grad.click()
            await asyncio.sleep(3)
            print("🎉 成功跳轉至 【 SB0107-畢業門檻與離校手續 】 頁面！")
            print(f"目前網址: {page.url}")

            html_sb0107 = await page.get_content()
            with open("sb0107.html", "w", encoding="utf-8") as f:
                f.write(html_sb0107)
            print("📄 已儲存 SB0107 網頁原始碼！")
            
    # 【目標二： SD0103-成績與課程計畫對照查詢 】
    print("\n👉 點擊展開「成績資訊」選單...")
    menu_grades = await page.select("html > body > nav > div:nth-of-type(2) > ul > li:nth-of-type(4) > a")
    if menu_grades:
        await menu_grades.click()
        await asyncio.sleep(1.5) 
        
        # 👉 更新為最精準的中文名稱
        print("👉 尋找並點擊「SD0103-成績與課程計畫對照查詢」...")
        target_grades = await page.find("SD0103-成績與課程計畫對照查詢") 
        if target_grades:
            await target_grades.click()
            await asyncio.sleep(3)
            print("🎉 成功跳轉至 【 SD0103-成績與課程計畫對照查詢 】 頁面！")
            print(f"目前網址: {page.url}")

            html_sd0103 = await page.get_content()
            with open("sd0103.html", "w", encoding="utf-8") as f:
                f.write(html_sd0103)
            print("📄 已儲存 SD0103 網頁原始碼！")

    print("\n✅ 所有導航任務展示完畢！網頁將在 5 秒後自動關閉...")
    await asyncio.sleep(5)
    browser.stop()

if __name__ == "__main__":
    import sys
    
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