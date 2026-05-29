import os
import uuid

def fix_dataset_filenames(target_dir):
    """自動尋找沒有底線的檔案，並補上隨機亂碼後綴"""
    if not os.path.exists(target_dir):
        print(f"❌ 找不到目標資料夾: {target_dir}")
        return
        
    print(f"🔍 開始掃描資料夾: {target_dir}")
    fix_count = 0
    
    for filename in os.listdir(target_dir):
        # 只處理圖片檔案
        if not filename.lower().endswith(('.png', '.jpg', '.jpeg')):
            continue
            
        base_name, ext = os.path.splitext(filename)
        
        # 🚨 關鍵判斷：如果檔名裡面沒有底線 '_'，代表少了亂碼後綴
        if '_' not in base_name:
            label = base_name  # 此時整個主檔名就是正確答案
            
            # 重新組合成標準格式：標籤_8位隨機碼.副檔名
            new_filename = f"{label}_{uuid.uuid4().hex[:8]}{ext}"
            
            old_path = os.path.join(target_dir, filename)
            new_path = os.path.join(target_dir, new_filename)
            
            # 執行重新命名
            os.rename(old_path, new_path)
            fix_count += 1
            print(f"🔧 已修正: {filename} -> {new_filename}")

    print(f"\n🎉 處理完畢！共自動修正了 {fix_count} 張格式不符的圖片。")

if __name__ == "__main__":
    # 填入你目前存放圖片的實際資料夾路徑（二選一修改即可）
    # 選擇 1：如果你要在準備訓練的暫存區修正
    target_path = r"E:\py_code\SchoolScraper\captcha_dataset_v2"
    
    # 選擇 2：如果你已經把圖放到訓練專案裡了，可以直接指到這裡修正
    # target_path = r"E:\py_code\SchoolScraper\dddd_trainer\projects\usc_model\images"
    
    fix_dataset_filenames(target_path)