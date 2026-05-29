import os
import shutil
import uuid

def format_dataset(source_dir="captcha_dataset", output_dir="ready_for_train"):
    """將人工標記的題庫檔名正規化，避免特殊符號導致訓練失敗"""
    
    if not os.path.exists(source_dir):
        print(f"❌ 找不到來源資料夾 '{source_dir}'")
        return
        
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"📁 已建立正規化資料夾: {output_dir}")

    valid_count = 0
    
    for filename in os.listdir(source_dir):
        if not filename.lower().endswith(('.png', '.jpg', '.jpeg')):
            continue
            
        # 1. 萃取正確答案 (處理 Windows 自動產生的括號，如 "atxa4 (1).png" -> "atxa4")
        base_name = os.path.splitext(filename)[0]
        label = base_name.split(' ')[0].split('_')[0]
        
        # 2. 過濾掉可能忘記改檔名的原始檔案 (例如還帶有 captcha_ 前綴的)
        if "captcha" in label.lower():
            print(f"⚠️ 跳過未標記檔案: {filename}")
            continue
            
        # 3. 產生訓練框架最喜歡的安全檔名格式： 標籤_隨機碼.png
        # 例如： atxa4_a1b2c3d4.png
        safe_filename = f"{label}_{uuid.uuid4().hex[:8]}.png"
        
        source_path = os.path.join(source_dir, filename)
        target_path = os.path.join(output_dir, safe_filename)
        
        # 複製並重新命名到新資料夾
        shutil.copy2(source_path, target_path)
        valid_count += 1

    print(f"\n🎉 正規化完成！共成功處理 {valid_count} 張圖片。")
    print(f"👉 請檢查 '{output_dir}' 資料夾，這將是我們餵給模型的最終教材！")

if __name__ == "__main__":
    format_dataset()