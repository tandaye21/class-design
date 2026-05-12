"""
配置文件 — 数据库连接和应用配置
"""
import os

# MongoDB 连接配置
MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "vehicle_dispatch"

# Flask 配置
SECRET_KEY = os.urandom(24).hex()  # 会话加密密钥，每次启动随机生成
