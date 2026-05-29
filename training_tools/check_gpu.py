import torch

def check_gpu_status():
    print("🔍 正在檢查 PyTorch GPU 狀態...")
    
    # 檢查 CUDA (GPU 加速) 是否可用
    is_available = torch.cuda.is_available()
    print(f"👉 CUDA 是否可用: {is_available}")
    
    if is_available:
        # 取得顯示卡數量
        gpu_count = torch.cuda.device_count()
        print(f"👉 偵測到的 GPU 數量: {gpu_count}")
        
        # 取得顯示卡名稱
        gpu_name = torch.cuda.get_device_name(0)
        print(f"🎉 成功連線至顯示卡: {gpu_name}")
        print("準備好開始極速煉丹了！")
    else:
        print("⚠️ 糟糕！PyTorch 沒有偵測到 GPU，可能會使用 CPU 進行緩慢訓練。")

if __name__ == "__main__":
    check_gpu_status()