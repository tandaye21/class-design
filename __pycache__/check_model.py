import os

# HuggingFace 默认缓存路径
cache_root = os.path.expanduser("~/.cache/huggingface/hub")
print(f"正在检查缓存目录：{cache_root}")

# 检查 Qwen2-7B-Instruct 模型是否存在
model_folder_name = "models--qwen--Qwen2-7B-Instruct"
model_path = os.path.join(cache_root, model_folder_name)

if os.path.exists(model_path):
    print(f"\n✅ 找到模型文件夹：{model_path}")
    # 检查里面的文件
    files = os.listdir(model_path)
    print(f"文件夹内文件列表：{files}")
else:
    print(f"\n❌ 未找到模型文件夹：{model_path}")