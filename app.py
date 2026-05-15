"""
Flask 主程序 — 车辆调度管理系统 Web 版
包含所有路由和视图函数，负责处理 HTTP 请求和响应
"""
import os
import sys
import uuid
from datetime import datetime
from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, jsonify
)
from pymongo import errors
from bson.objectid import ObjectId
from werkzeug.utils import secure_filename

import config
from models import (
    get_db, VehicleModel, DriverModel,
    ApplicationModel, DispatchModel
)

app = Flask(__name__)
app.secret_key = config.SECRET_KEY

# 头像上传配置
PORTRAIT_FOLDER = os.path.join(app.static_folder, "portraits")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
if not os.path.exists(PORTRAIT_FOLDER):
    os.makedirs(PORTRAIT_FOLDER)

# 模板上下文 — 让所有模板可用 datetime.now()
@app.context_processor
def inject_now():
    return {"now": datetime.now}

# ── 全局异常处理：当 MongoDB 无法连接时显示友好提示 ──

@app.errorhandler(errors.ServerSelectionTimeoutError)
def handle_db_error(e):
    return render_template("error.html",
        title="数据库连接失败",
        message="无法连接到 MongoDB！请确保 MongoDB 服务已启动。"
    ), 500


# ════════════════════════════════════════════════
#  首页 — 仪表盘
# ════════════════════════════════════════════════

@app.route("/")
def index():
    """仪表盘首页，显示各模块概要数据"""
    try:
        db, client = get_db()
    except errors.ServerSelectionTimeoutError:
        return render_template("error.html",
            title="数据库连接失败",
            message="无法连接到 MongoDB！请先启动 MongoDB 服务。"
        )

    vehicle_model = VehicleModel(db)
    driver_model = DriverModel(db)
    app_model = ApplicationModel(db)
    dispatch_model = DispatchModel(db)

    stats = {
        "vehicle_total": vehicle_model.count(),
        "vehicle_available": vehicle_model.count("available"),
        "driver_total": driver_model.count(),
        "driver_available": driver_model.count("available"),
        "pending_apps": app_model.count("pending"),
        "active_dispatches": dispatch_model.count("dispatched"),
        "completed_dispatches": dispatch_model.count("completed"),
    }

    # 最新5条调度记录
    recent_dispatches = dispatch_model.get_all()[:5]

    client.close()
    return render_template("index.html", stats=stats,
                           recent_dispatches=recent_dispatches)


# ════════════════════════════════════════════════
#  车辆管理模块
# ════════════════════════════════════════════════

@app.route("/vehicles")
def vehicles():
    """车辆列表页，支持搜索"""
    db, client = get_db()
    model = VehicleModel(db)

    keyword = request.args.get("keyword", "")
    status = request.args.get("status", "")
    v_type = request.args.get("type", "")

    if keyword or status or v_type:
        docs = model.search(keyword=keyword, status=status or None, v_type=v_type or None)
    else:
        docs = model.get_all()

    client.close()
    return render_template("vehicles.html", vehicles=docs,
                           keyword=keyword, status_filter=status)


@app.route("/vehicles/add", methods=["POST"])
def vehicle_add():
    """添加车辆"""
    db, client = get_db()
    model = VehicleModel(db)

    plate = request.form.get("plate", "").strip()
    if not plate:
        flash("请输入车牌号！", "danger")
        return redirect(url_for("vehicles"))

    if model.get_by_plate(plate):
        flash(f"车牌号 {plate} 已存在！", "danger")
        return redirect(url_for("vehicles"))

    purchase_date = None
    if request.form.get("purchase_date"):
        try:
            purchase_date = datetime.strptime(request.form["purchase_date"], "%Y-%m-%d")
        except ValueError:
            pass

    data = {
        "plate": plate,
        "brand": request.form.get("brand", ""),
        "model": request.form.get("model", ""),
        "type": request.form.get("type", ""),
        "capacity": int(request.form.get("capacity", 5)),
        "purchase_date": purchase_date
    }
    model.create(data)
    flash(f"车辆 {plate} 添加成功！", "success")
    client.close()
    return redirect(url_for("vehicles"))


@app.route("/vehicles/edit/<vehicle_id>", methods=["POST"])
def vehicle_edit(vehicle_id):
    """编辑车辆"""
    db, client = get_db()
    model = VehicleModel(db)

    data = {
        "brand": request.form.get("brand", ""),
        "model": request.form.get("model", ""),
        "type": request.form.get("type", ""),
        "capacity": int(request.form.get("capacity", 5)),
    }

    if request.form.get("mileage"):
        data["mileage"] = int(request.form.get("mileage", 0))

    model.update(vehicle_id, data)
    flash("车辆信息已更新！", "success")
    client.close()
    return redirect(url_for("vehicles"))


@app.route("/vehicles/delete/<vehicle_id>", methods=["POST"])
def vehicle_delete(vehicle_id):
    """删除车辆"""
    db, client = get_db()
    VehicleModel(db).delete(vehicle_id)
    flash("车辆已删除！", "success")
    client.close()
    return redirect(url_for("vehicles"))


@app.route("/vehicles/status/<vehicle_id>", methods=["POST"])
def vehicle_status(vehicle_id):
    """更新车辆状态"""
    db, client = get_db()
    new_status = request.form.get("status", "available")
    VehicleModel(db).update_status(vehicle_id, new_status)
    flash("车辆状态已更新！", "success")
    client.close()
    return redirect(url_for("vehicles"))


# ════════════════════════════════════════════════
#  驾驶员管理模块
# ════════════════════════════════════════════════

# 头像文件类型校验
def allowed_file(filename):
    return "." in filename and \
           filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/drivers")
def drivers():
    """驾驶员列表页"""
    db, client = get_db()
    model = DriverModel(db)

    name = request.args.get("name", "")
    status = request.args.get("status", "")
    docs = model.search(name=name or None, status=status or None) \
           if name or status else model.get_all()

    client.close()
    return render_template("drivers.html", drivers=docs,
                           search_name=name, status_filter=status)


@app.route("/drivers/add", methods=["POST"])
def driver_add():
    """添加驾驶员"""
    db, client = get_db()
    model = DriverModel(db)

    phone = request.form.get("phone", "").strip()
    if not phone:
        flash("请输入手机号！", "danger")
        return redirect(url_for("drivers"))

    if model.get_by_phone(phone):
        flash(f"手机号 {phone} 已存在！", "danger")
        return redirect(url_for("drivers"))

    hire_date = None
    if request.form.get("hire_date"):
        try:
            hire_date = datetime.strptime(request.form["hire_date"], "%Y-%m-%d")
        except ValueError:
            pass

    data = {
        "name": request.form.get("name", ""),
        "phone": phone,
        "license_type": request.form.get("license_type", "C1"),
        "license_number": request.form.get("license_number", ""),
        "experience_years": int(request.form.get("experience_years", 1)),
        "hire_date": hire_date
    }

    # 处理头像上传
    file = request.files.get("portrait")
    if file and file.filename and allowed_file(file.filename):
        ext = file.filename.rsplit(".", 1)[1].lower()
        filename = f"{uuid.uuid4().hex}.{ext}"
        file.save(os.path.join(PORTRAIT_FOLDER, filename))
        data["portrait"] = filename

    model.create(data)
    flash(f"驾驶员 {data['name']} 添加成功！", "success")
    client.close()
    return redirect(url_for("drivers"))


@app.route("/drivers/edit/<driver_id>", methods=["POST"])
def driver_edit(driver_id):
    """编辑驾驶员"""
    db, client = get_db()
    data = {
        "name": request.form.get("name", ""),
        "license_type": request.form.get("license_type", ""),
        "experience_years": int(request.form.get("experience_years", 0)),
    }
    DriverModel(db).update(driver_id, data)
    flash("驾驶员信息已更新！", "success")
    client.close()
    return redirect(url_for("drivers"))


@app.route("/drivers/delete/<driver_id>", methods=["POST"])
def driver_delete(driver_id):
    """删除驾驶员"""
    db, client = get_db()
    DriverModel(db).delete(driver_id)
    flash("驾驶员已删除！", "success")
    client.close()
    return redirect(url_for("drivers"))


@app.route("/drivers/status/<driver_id>", methods=["POST"])
def driver_status(driver_id):
    """更新驾驶员状态"""
    db, client = get_db()
    new_status = request.form.get("status", "available")
    DriverModel(db).set_status(driver_id, new_status)
    flash("驾驶员状态已更新！", "success")
    client.close()
    return redirect(url_for("drivers"))


@app.route("/drivers/portrait", methods=["POST"])
def driver_upload_portrait():
    """上传驾驶员头像"""
    driver_id = request.form.get("driver_id")
    if not driver_id:
        flash("参数错误！", "danger")
        return redirect(url_for("drivers"))

    file = request.files.get("portrait")
    if not file or not file.filename:
        flash("请选择头像文件！", "danger")
        return redirect(url_for("drivers"))

    if not allowed_file(file.filename):
        flash("不支持的图片格式！仅限 png, jpg, jpeg, gif, webp", "danger")
        return redirect(url_for("drivers"))

    ext = file.filename.rsplit(".", 1)[1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"
    file.save(os.path.join(PORTRAIT_FOLDER, filename))

    db, client = get_db()
    DriverModel(db).update_portrait(driver_id, filename)
    client.close()

    flash("头像更新成功！", "success")
    return redirect(url_for("drivers"))


# ════════════════════════════════════════════════
#  用车申请管理模块
# ════════════════════════════════════════════════

@app.route("/applications")
def applications():
    """申请列表页"""
    db, client = get_db()
    model = ApplicationModel(db)
    status_filter = request.args.get("status", "")
    docs = model.get_all(status=status_filter or None)
    client.close()
    return render_template("applications.html", applications=docs,
                           status_filter=status_filter)


@app.route("/applications/add", methods=["POST"])
def application_add():
    """提交用车申请"""
    db, client = get_db()

    start_time = end_time = None
    try:
        if request.form.get("start_time"):
            start_time = datetime.strptime(request.form["start_time"], "%Y-%m-%dT%H:%M")
        if request.form.get("end_time"):
            end_time = datetime.strptime(request.form["end_time"], "%Y-%m-%dT%H:%M")
    except ValueError:
        pass

    data = {
        "applicant": request.form.get("applicant", ""),
        "department": request.form.get("department", ""),
        "reason": request.form.get("reason", ""),
        "destination": request.form.get("destination", ""),
        "passenger_count": int(request.form.get("passenger_count", 1)),
        "start_time": start_time,
        "end_time": end_time,
    }
    ApplicationModel(db).create(data)
    flash("用车申请已提交！请点击「通过」按钮审批后即可派车。", "success")
    client.close()
    return redirect(url_for("applications"))


@app.route("/applications/review/<app_id>", methods=["POST"])
def application_review(app_id):
    """审批申请（通过/驳回）"""
    db, client = get_db()
    action = request.form.get("action", "")
    if action == "approve":
        ApplicationModel(db).review(app_id, "approved")
        flash("申请已通过！请前往「调度管理」进行派车。", "success")
    elif action == "reject":
        notes = request.form.get("notes", "")
        ApplicationModel(db).review(app_id, "rejected", notes)
        flash("申请已驳回！", "warning")
    client.close()
    return redirect(url_for("applications"))


# ════════════════════════════════════════════════
#  调度管理模块（核心）
# ════════════════════════════════════════════════

@app.route("/dispatch")
def dispatch():
    """调度记录列表页"""
    db, client = get_db()
    status_filter = request.args.get("status", "")
    dispatch_model = DispatchModel(db)
    docs = dispatch_model.get_all(status=status_filter or None)
    client.close()
    return render_template("dispatch.html", records=docs,
                           status_filter=status_filter)


@app.route("/dispatch/create", methods=["GET", "POST"])
def dispatch_create():
    """派车页面（GET 显示表单，POST 执行派车）"""
    db, client = get_db()

    if request.method == "POST":
        # 执行派车
        app_id = request.form.get("application_id")
        vehicle_id = request.form.get("vehicle_id")
        driver_id = request.form.get("driver_id")

        if not all([app_id, vehicle_id, driver_id]):
            flash("请完整选择申请、车辆和驾驶员！", "danger")
            return redirect(url_for("dispatch_create"))

        start_odo = int(request.form.get("start_odometer", 0))

        # 获取关联数据
        app_model = ApplicationModel(db)
        app_data = app_model.get_by_id(app_id)

        # 创建调度记录
        dispatch_model = DispatchModel(db)
        record = {
            "application_id": ObjectId(app_id),
            "vehicle_id": ObjectId(vehicle_id),
            "driver_id": ObjectId(driver_id),
            "applicant": app_data.get("applicant", ""),
            "department": app_data.get("department", ""),
            "destination": app_data.get("destination", ""),
            "plate": request.form.get("plate", ""),
            "driver_name": request.form.get("driver_name", ""),
            "dispatch_time": datetime.now(),
            "expected_return_time": app_data.get("end_time"),
            "start_odometer": start_odo,
            "status": "dispatched",
        }
        dispatch_model.create(record)

        # 更新车辆状态
        VehicleModel(db).update_status(vehicle_id, "dispatched")
        VehicleModel(db).collection.update_one(
            {"_id": ObjectId(vehicle_id)},
            {"$inc": {"dispatch_count": 1}}
        )

        # 更新驾驶员状态
        DriverModel(db).set_status(driver_id, "driving")
        DriverModel(db).collection.update_one(
            {"_id": ObjectId(driver_id)},
            {"$inc": {"dispatch_count": 1}}
        )

        flash("派车成功！", "success")
        client.close()
        return redirect(url_for("dispatch"))

    # GET 请求：显示派车表单
    app_model = ApplicationModel(db)
    dispatch_model = DispatchModel(db)

    used_ids = dispatch_model.get_dispatched_application_ids()
    approved_apps = app_model.get_approved_unused(used_ids)
    available_vehicles = VehicleModel(db).get_available()
    available_drivers = DriverModel(db).get_available()

    selected_app_id = request.args.get("app_id", "")

    client.close()
    return render_template("dispatch_create.html",
                           applications=approved_apps,
                           vehicles=available_vehicles,
                           drivers=available_drivers,
                           selected_app_id=selected_app_id)


@app.route("/dispatch/complete/<record_id>", methods=["POST"])
def dispatch_complete(record_id):
    """归还车辆（完成调度）"""
    db, client = get_db()
    dispatch_model = DispatchModel(db)
    end_odo = int(request.form.get("end_odometer", 0))

    record = dispatch_model.get_by_id(record_id)
    if not record:
        flash("调度记录不存在！", "danger")
        return redirect(url_for("dispatch"))

    # 计算行驶里程
    mileage_delta = max(0, end_odo - record.get("start_odometer", 0))

    dispatch_model.complete(record_id, end_odo)

    # 更新车辆状态
    VehicleModel(db).update_status(
        str(record["vehicle_id"]), "available",
        inc_mileage=mileage_delta
    )

    # 更新驾驶员状态
    DriverModel(db).set_status(str(record["driver_id"]), "available")

    flash(f"车辆已归还！本次行驶 {mileage_delta} 公里", "success")
    client.close()
    return redirect(url_for("dispatch"))


@app.route("/dispatch/cancel/<record_id>", methods=["POST"])
def dispatch_cancel(record_id):
    """取消调度"""
    db, client = get_db()
    dispatch_model = DispatchModel(db)
    record = dispatch_model.get_by_id(record_id)

    if not record:
        flash("调度记录不存在！", "danger")
        return redirect(url_for("dispatch"))

    dispatch_model.cancel(record_id)
    VehicleModel(db).update_status(str(record["vehicle_id"]), "available")
    DriverModel(db).set_status(str(record["driver_id"]), "available")

    flash("调度已取消！", "warning")
    client.close()
    return redirect(url_for("dispatch"))


# ════════════════════════════════════════════════
#  数据统计模块
# ════════════════════════════════════════════════

@app.route("/stats")
def stats():
    """统计仪表板"""
    db, client = get_db()
    dispatch_model = DispatchModel(db)
    vehicle_model = VehicleModel(db)
    driver_model = DriverModel(db)

    # 车辆使用排行
    vehicle_stats = dispatch_model.vehicle_usage_stats()
    vehicle_rank = []
    for vs in vehicle_stats:
        v = vehicle_model.get_by_id(str(vs["_id"]))
        if v:
            vehicle_rank.append({
                "plate": v.get("plate"),
                "brand": v.get("brand"),
                "model": v.get("model"),
                "dispatch_times": vs["dispatch_times"]
            })
    vehicle_rank.sort(key=lambda x: x["dispatch_times"], reverse=True)

    # 驾驶员工作量排行
    driver_stats = dispatch_model.driver_workload_stats()
    driver_rank = []
    for ds in driver_stats:
        d = driver_model.get_by_id(str(ds["_id"]))
        if d:
            driver_rank.append({
                "name": d.get("name"),
                "phone": d.get("phone"),
                "completed_times": ds["completed_times"]
            })
    driver_rank.sort(key=lambda x: x["completed_times"], reverse=True)

    # 部门统计
    dept_stats = dispatch_model.department_stats()

    # 月度统计
    monthly = dispatch_model.monthly_stats()

    # 快捷数字
    overview = {
        "total_dispatches": dispatch_model.count({"$ne": "cancelled"}),
        "completed_dispatches": dispatch_model.count("completed"),
        "total_vehicles": vehicle_model.count(),
        "total_drivers": driver_model.count(),
    }

    client.close()
    return render_template("stats.html",
                           vehicle_rank=vehicle_rank,
                           driver_rank=driver_rank,
                           dept_stats=dept_stats,
                           monthly=monthly,
                           overview=overview)


# ════════════════════════════════════════════════
#  示例数据初始化
# ════════════════════════════════════════════════

@app.route("/init_data")
def init_data():
    """初始化示例数据 — 清空并重新插入"""
    try:
        db, client = get_db()
    except errors.ServerSelectionTimeoutError:
        flash("无法连接数据库！", "danger")
        return redirect(url_for("index"))

    # 清空集合
    db["vehicles"].delete_many({})
    db["drivers"].delete_many({})
    db["applications"].delete_many({})
    db["dispatch_records"].delete_many({})

    # 扫描已有头像文件
    available_portraits = {}
    if os.path.exists(PORTRAIT_FOLDER):
        for fname in os.listdir(PORTRAIT_FOLDER):
            name_key = fname.rsplit(".", 1)[0].lower().replace("_", "")
            available_portraits[name_key] = fname

    def get_portrait(name):
        """根据姓名匹配已有头像文件"""
        for key in [f"frieren{name}", name,
                    {"芙莉莲": "frieren", "菲伦": "fern", "休塔尔克": "stark",
                     "海塔": "heiter", "艾泽": "eisen", "赞恩": "sein",
                     "辛美尔": "himmel"}.get(name, "")]:
            if key in available_portraits:
                return available_portraits[key]
        return ""

    # 插入示例车辆
    sample_vehicles = [
        {"plate": "京A88888", "brand": "丰田", "model": "凯美瑞", "type": "轿车",
         "capacity": 5, "status": "available", "mileage": 12000, "dispatch_count": 0,
         "purchase_date": datetime(2024, 3, 1), "create_time": datetime.now(), "update_time": datetime.now()},
        {"plate": "京A66666", "brand": "大众", "model": "帕萨特", "type": "轿车",
         "capacity": 5, "status": "available", "mileage": 8500, "dispatch_count": 0,
         "purchase_date": datetime(2024, 6, 15), "create_time": datetime.now(), "update_time": datetime.now()},
        {"plate": "京A77777", "brand": "别克", "model": "GL8", "type": "客车",
         "capacity": 7, "status": "available", "mileage": 20000, "dispatch_count": 0,
         "purchase_date": datetime(2023, 9, 1), "create_time": datetime.now(), "update_time": datetime.now()},
        {"plate": "京A55555", "brand": "福特", "model": "全顺", "type": "货车",
         "capacity": 3, "status": "available", "mileage": 35000, "dispatch_count": 0,
         "purchase_date": datetime(2023, 1, 1), "create_time": datetime.now(), "update_time": datetime.now()},
        {"plate": "京A33333", "brand": "本田", "model": "CR-V", "type": "SUV",
         "capacity": 5, "status": "available", "mileage": 5000, "dispatch_count": 0,
         "purchase_date": datetime(2025, 2, 1), "create_time": datetime.now(), "update_time": datetime.now()},
    ]
    db["vehicles"].insert_many(sample_vehicles)

    # 插入示例驾驶员（芙莉莲角色）
    sample_drivers = [
        {"name": "芙莉莲", "phone": "13800001111", "license_type": "C1",
         "license_number": "FR20240101ELF001", "experience_years": 8,
         "status": "available", "hire_date": datetime(2020, 3, 1),
         "portrait": get_portrait("芙莉莲"), "dispatch_count": 0,
         "create_time": datetime.now(), "update_time": datetime.now()},
        {"name": "菲伦", "phone": "13800002222", "license_type": "A1",
         "license_number": "FR20240102HMN002", "experience_years": 3,
         "status": "available", "hire_date": datetime(2022, 6, 1),
         "portrait": get_portrait("菲伦"), "dispatch_count": 0,
         "create_time": datetime.now(), "update_time": datetime.now()},
        {"name": "休塔尔克", "phone": "13800003333", "license_type": "C1",
         "license_number": "FR20240103WAR003", "experience_years": 5,
         "status": "available", "hire_date": datetime(2021, 9, 1),
         "portrait": get_portrait("休塔尔克"), "dispatch_count": 0,
         "create_time": datetime.now(), "update_time": datetime.now()},
        {"name": "海塔", "phone": "13800004444", "license_type": "B2",
         "license_number": "FR20240104PRI004", "experience_years": 15,
         "status": "available", "hire_date": datetime(2018, 4, 1),
         "portrait": get_portrait("海塔"), "dispatch_count": 0,
         "create_time": datetime.now(), "update_time": datetime.now()},
        {"name": "艾泽", "phone": "13800005555", "license_type": "A2",
         "license_number": "FR20240105DWF005", "experience_years": 20,
         "status": "available", "hire_date": datetime(2015, 1, 1),
         "portrait": get_portrait("艾泽"), "dispatch_count": 0,
         "create_time": datetime.now(), "update_time": datetime.now()},
        {"name": "赞恩", "phone": "13800006666", "license_type": "C1",
         "license_number": "FR20240106PRI006", "experience_years": 7,
         "status": "available", "hire_date": datetime(2020, 8, 1),
         "portrait": get_portrait("赞恩"), "dispatch_count": 0,
         "create_time": datetime.now(), "update_time": datetime.now()},
        {"name": "辛美尔", "phone": "13800007777", "license_type": "A1",
         "license_number": "FR20240107HRO007", "experience_years": 12,
         "status": "available", "hire_date": datetime(2017, 5, 1),
         "portrait": get_portrait("辛美尔"), "dispatch_count": 0,
         "create_time": datetime.now(), "update_time": datetime.now()},
    ]
    db["drivers"].insert_many(sample_drivers)

    # 插入示例申请
    sample_apps = [
        {"applicant": "刘经理", "department": "销售部", "reason": "客户拜访",
         "destination": "天津", "passenger_count": 3, "status": "pending",
         "start_time": datetime(2026, 5, 12, 9, 0),
         "end_time": datetime(2026, 5, 12, 17, 0),
         "create_time": datetime.now(), "update_time": datetime.now(), "notes": ""},
        {"applicant": "陈主管", "department": "人事部", "reason": "招聘用车",
         "destination": "北京西站", "passenger_count": 2, "status": "pending",
         "start_time": datetime(2026, 5, 11, 8, 0),
         "end_time": datetime(2026, 5, 11, 12, 0),
         "create_time": datetime.now(), "update_time": datetime.now(), "notes": ""},
    ]
    db["applications"].insert_many(sample_apps)

    flash(f"示例数据初始化完成！已添加 {len(sample_vehicles)} 辆车 + "
          f"{len(sample_drivers)} 名驾驶员 + {len(sample_apps)} 条申请", "success")
    client.close()
    return redirect(url_for("index"))


# ════════════════════════════════════════════════
#  程序入口
# ════════════════════════════════════════════════

if __name__ == "__main__":
    # 启动前先检查 MongoDB 是否可连接
    try:
        db, client = get_db()
        client.close()
        print("✓ MongoDB 连接成功")
    except errors.ServerSelectionTimeoutError:
        print("✗ 无法连接到 MongoDB！请确保 MongoDB 服务已启动。")
        print("  提示: 打开 MongoDB Compass 或运行 mongod 启动服务。")
        sys.exit(1)

    print("✓ 车辆调度管理系统 Web 版启动中...")
    print("  访问地址: http://127.0.0.1:5000")
    app.run(debug=True, host="127.0.0.1", port=5000)
