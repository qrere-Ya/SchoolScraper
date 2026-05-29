import asyncio
import nodriver as uc
import ddddocr
import os

async def test_live_captcha():
    # 1. 載入我們親手訓練的「實踐最強大腦」
    print("🧠 正在載入 custom.onnx 模型...")
    model_path = os.path.join("ocr_model", "custom.onnx")
    charset_path = os.path.join("ocr_model", "charsets.json")
    
    # 透過 import_onnx_path 參數載入自訂模型，並關閉預設模型
    ocr = ddddocr.DdddOcr(
        det=False, 
        ocr=False, 
        import_onnx_path=model_path, 
        charsets_path=charset_path,
        show_ad=False
    )
    
    # 2. 啟動瀏覽器並前往實踐大學登入頁
    print("🌐 啟動無頭瀏覽器前往實踐大學...")
    browser = await uc.start()
    page = await browser.get('https://ap.usc.edu.tw/STU1/Login.aspx')
    
    # 給圖片一點時間載入
    await asyncio.sleep(2)
    
    # 3. 抓取驗證碼圖片
    print("📸 擷取即時驗證碼圖片...")
    captcha_element = await page.select("form > div:nth-of-type(3) > div > font > div:nth-of-type(2) > a > img")
    test_img_path = "test_live.png"
    await captcha_element.save_screenshot(test_img_path)
    
    # 4. 送入模型進行辨識
    print("🔍 進行 AI 辨識...")
    with open(test_img_path, 'rb') as f:
        img_bytes = f.read()
        
    result = ocr.classification(img_bytes)
    
    # 5. 輸出成果
    print("="*40)
    print(f"🎉 辨識結果出爐: 【 {result} 】")
    print("="*40)
    print(f"👉 你可以打開專案資料夾裡的 '{test_img_path}'，用肉眼核對看看 AI 有沒有答對！")
    
    # 關閉瀏覽器
    browser.stop()

if __name__ == "__main__":
    asyncio.run(test_live_captcha())