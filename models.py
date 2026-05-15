"""
数据模型层 — 封装所有 MongoDB 数据库操作
每个模块对应一个 Model 类，包含增删改查方法
"""
from datetime import datetime
from pymongo import MongoClient, errors, DESCENDING
from bson.objectid import ObjectId
import config


# ──────────────────────────────────────────────
#  数据库连接（全局单例）
# ──────────────────────────────────────────────

def get_db():
    """获取数据库连接，如果 MongoDB 未启动则抛出异常"""
    client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=3000)
    client.admin.command("ping")  # 测试连接
    return client[config.DB_NAME], client


# ──────────────────────────────────────────────
#  车辆模型
# ──────────────────────────────────────────────

class VehicleModel:
    """车辆数据操作类"""

    def __init__(self, db):
        self.collection = db["vehicles"]

    def get_all(self):
        """获取所有车辆，按创建时间倒序"""
        return list(self.collection.find().sort("create_time", DESCENDING))

    def get_by_id(self, vehicle_id):
        """根据 ID 获取车辆"""
        return self.collection.find_one({"_id": ObjectId(vehicle_id)})

    def get_by_plate(self, plate):
        """根据车牌号查找"""
        return self.collection.find_one({"plate": plate})

    def get_available(self):
        """获取空闲车辆"""
        return list(self.collection.find({"status": "available"}))

    def search(self, keyword=None, status=None, v_type=None):
        """条件搜索车辆"""
        query = {}
        if keyword:
            query["$or"] = [
                {"plate": {"$regex": keyword}},
                {"brand": {"$regex": keyword, "$options": "i"}}
            ]
        if status:
            query["status"] = status
        if v_type:
            query["type"] = v_type
        return list(self.collection.find(query).sort("create_time", DESCENDING))

    def create(self, data):
        """添加新车"""
        data["status"] = "available"
        data["mileage"] = 0
        data["dispatch_count"] = 0
        data["create_time"] = datetime.now()
        data["update_time"] = datetime.now()
        return self.collection.insert_one(data)

    def update(self, vehicle_id, data):
        """更新车辆信息"""
        data["update_time"] = datetime.now()
        return self.collection.update_one(
            {"_id": ObjectId(vehicle_id)},
            {"$set": data}
        )

    def delete(self, vehicle_id):
        """删除车辆"""
        return self.collection.delete_one({"_id": ObjectId(vehicle_id)})

    def update_status(self, vehicle_id, status, inc_mileage=0):
        """更新车辆状态，可选增加里程"""
        update = {"$set": {"status": status, "update_time": datetime.now()}}
        if inc_mileage:
            update["$inc"] = {"mileage": inc_mileage}
        return self.collection.update_one(
            {"_id": ObjectId(vehicle_id)}, update
        )

    def count(self, status=None):
        """统计车辆数量"""
        query = {"status": status} if status else {}
        return self.collection.count_documents(query)


# ──────────────────────────────────────────────
#  驾驶员模型
# ──────────────────────────────────────────────

class DriverModel:
    """驾驶员数据操作类"""

    def __init__(self, db):
        self.collection = db["drivers"]

    def get_all(self):
        return list(self.collection.find().sort("create_time", DESCENDING))

    def get_by_id(self, driver_id):
        return self.collection.find_one({"_id": ObjectId(driver_id)})

    def get_by_phone(self, phone):
        return self.collection.find_one({"phone": phone})

    def get_available(self):
        return list(self.collection.find({"status": "available"}))

    def search(self, name=None, status=None):
        query = {}
        if name:
            query["name"] = {"$regex": name}
        if status:
            query["status"] = status
        return list(self.collection.find(query).sort("create_time", DESCENDING))

    def create(self, data):
        data["status"] = "available"
        data["dispatch_count"] = 0
        data["portrait"] = data.get("portrait", "")
        data["create_time"] = datetime.now()
        data["update_time"] = datetime.now()
        return self.collection.insert_one(data)

    def update(self, driver_id, data):
        data["update_time"] = datetime.now()
        return self.collection.update_one(
            {"_id": ObjectId(driver_id)},
            {"$set": data}
        )

    def update_portrait(self, driver_id, filename):
        return self.collection.update_one(
            {"_id": ObjectId(driver_id)},
            {"$set": {"portrait": filename, "update_time": datetime.now()}}
        )

    def delete(self, driver_id):
        return self.collection.delete_one({"_id": ObjectId(driver_id)})

    def set_status(self, driver_id, status):
        return self.collection.update_one(
            {"_id": ObjectId(driver_id)},
            {"$set": {"status": status, "update_time": datetime.now()}}
        )

    def count(self, status=None):
        query = {"status": status} if status else {}
        return self.collection.count_documents(query)


# ──────────────────────────────────────────────
#  用车申请模型
# ──────────────────────────────────────────────

class ApplicationModel:
    """用车申请数据操作类"""

    def __init__(self, db):
        self.collection = db["applications"]

    def get_all(self, status=None):
        query = {"status": status} if status else {}
        return list(self.collection.find(query).sort("create_time", DESCENDING))

    def get_by_id(self, app_id):
        return self.collection.find_one({"_id": ObjectId(app_id)})

    def get_pending(self):
        """获取待审批申请"""
        return list(self.collection.find({"status": "pending"}).sort("create_time", DESCENDING))

    def get_approved_unused(self, dispatched_ids):
        """
        获取已通过但尚未调度的申请
        dispatched_ids: 已调度的申请 ID 列表
        """
        query = {"status": "approved"}
        if dispatched_ids:
            query["_id"] = {"$nin": [ObjectId(i) for i in dispatched_ids]}
        return list(self.collection.find(query).sort("create_time", DESCENDING))

    def create(self, data):
        data["status"] = "pending"
        data["create_time"] = datetime.now()
        data["update_time"] = datetime.now()
        data["notes"] = ""
        return self.collection.insert_one(data)

    def review(self, app_id, new_status, notes=""):
        """审批申请"""
        return self.collection.update_one(
            {"_id": ObjectId(app_id)},
            {"$set": {
                "status": new_status,
                "notes": notes,
                "update_time": datetime.now()
            }}
        )

    def count(self, status=None):
        query = {"status": status} if status else {}
        return self.collection.count_documents(query)


# ──────────────────────────────────────────────
#  调度记录模型
# ──────────────────────────────────────────────

class DispatchModel:
    """调度记录数据操作类"""

    def __init__(self, db):
        self.collection = db["dispatch_records"]

    def get_all(self, status=None):
        query = {"status": status} if status else {}
        return list(self.collection.find(query).sort("create_time", DESCENDING))

    def get_active(self):
        """获取正在执行中的调度"""
        return list(self.collection.find({"status": "dispatched"}).sort("dispatch_time", DESCENDING))

    def get_by_id(self, record_id):
        return self.collection.find_one({"_id": ObjectId(record_id)})

    def get_dispatched_application_ids(self):
        """获取已调度的申请 ID 列表"""
        records = self.collection.find({}, {"application_id": 1})
        return [str(r["application_id"]) for r in records if r.get("application_id")]

    def create(self, data):
        data["create_time"] = datetime.now()
        return self.collection.insert_one(data)

    def complete(self, record_id, end_odometer):
        """完成调度（归还车辆）"""
        return self.collection.update_one(
            {"_id": ObjectId(record_id)},
            {"$set": {
                "status": "completed",
                "actual_return_time": datetime.now(),
                "end_odometer": end_odometer
            }}
        )

    def cancel(self, record_id):
        """取消调度"""
        return self.collection.update_one(
            {"_id": ObjectId(record_id)},
            {"$set": {"status": "cancelled", "update_time": datetime.now()}}
        )

    # ── 以下为统计相关的聚合查询 ──

    def vehicle_usage_stats(self):
        """车辆使用频率统计"""
        pipeline = [
            {"$match": {"status": {"$ne": "cancelled"}}},
            {"$group": {
                "_id": "$vehicle_id",
                "dispatch_times": {"$sum": 1}
            }},
            {"$sort": {"dispatch_times": -1}}
        ]
        return list(self.collection.aggregate(pipeline))

    def driver_workload_stats(self):
        """驾驶员工作量统计"""
        pipeline = [
            {"$match": {"status": "completed"}},
            {"$group": {
                "_id": "$driver_id",
                "completed_times": {"$sum": 1}
            }},
            {"$sort": {"completed_times": -1}}
        ]
        return list(self.collection.aggregate(pipeline))

    def department_stats(self):
        """部门用车统计（含进行中和已完成的调度）"""
        pipeline = [
            {"$match": {"status": {"$ne": "cancelled"}}},
            {"$group": {
                "_id": "$department",
                "dispatch_times": {"$sum": 1},
                "applicants": {"$addToSet": "$applicant"}
            }},
            {"$sort": {"dispatch_times": -1}}
        ]
        return list(self.collection.aggregate(pipeline))

    def monthly_stats(self):
        """月度用车统计（含进行中和已完成的调度）"""
        pipeline = [
            {"$match": {"status": {"$ne": "cancelled"}}},
            {"$group": {
                "_id": {"year": {"$year": "$dispatch_time"}, "month": {"$month": "$dispatch_time"}},
                "dispatch_times": {"$sum": 1}
            }},
            {"$sort": {"_id.year": -1, "_id.month": -1}}
        ]
        return list(self.collection.aggregate(pipeline))

    def count(self, status=None):
        query = {"status": status} if status else {}
        return self.collection.count_documents(query)
