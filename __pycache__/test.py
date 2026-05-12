from huggingface_hub import snapshot_download

# 这就是你要用的 Qwen 模型
model_name = "qwen/Qwen2-7B-Instruct"

try:
    # 只查本地，不联网
    path = snapshot_download(model_name, local_files_only=True)
    print("=" * 50)
    print("✅ 恭喜！模型已经下载完成！")
    print(f"📂 模型所在路径：\n{path}")
    print("=" * 50)

except Exception as e:
    print("=" * 50)
    print("❌ 模型 **未下载** 或 **不完整**")
    print("❌ 你现在本地没有这个模型")
    print("=" * 50)