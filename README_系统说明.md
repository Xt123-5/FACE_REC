# 系统说明（问答版 README）

> 这份文档回答四件事：**后台是哪来的、抓拍帧率是不是永久的、有几个数据库、哪些功能涉及“两套存储/多表关联”**，
> 并在最后给出代码位置索引。
> 项目主线说明见同目录 `README.md`，需求逐条对照见 `需求实现说明.md`。
> 文中行号以当前代码为准，改动后可能偏移，按函数名检索即可。

---

## 1. “后台”是怎么来的

### 1.1 它不是我们写的页面，是 Django 自带的 admin

- 项目装了 Django 自带的 admin 应用：`simpleface/settings.py:36`（`INSTALLED_APPS` 里的 `django.contrib.admin`）；
- 路由只有一行：`simpleface/urls.py:7` → `path("admin/", admin.site.urls)`，所以地址是 `/admin/`；
- 我们的六张业务表在 `faceapp/admin.py` 里注册，才出现在后台上：
  - `Person`（考生）`:13`、`FaceFeature`（底库）`:20`、`ExamSession`（场次）`:31`、`ExamCandidate`（名单）`:39`、
    `RecognizeLog`（核验记录）`:45`、`MonitorLog`（监测记录）`:51`；
  - 场次页还挂了内联名单 `ExamCandidateInline`（`:25`），能在场次详情里直接看名单和累计离座。

### 1.2 谁能进

- 只有 `is_staff=True` 的账号能进，非 staff 访问会被弹回登录页；
- 现在只有管理员账号 `a / a` 满足（`scripts/init_data.py` 用 `create_superuser` 建的，`is_staff` + `is_superuser` 都为真）；
- 考生账号 `P001`~`P003` 是普通用户，进不去，也不该进。

### 1.3 后台能做什么、不能做什么

| 能做 | 说明 |
| --- | --- |
| 直接增删改六张表 | 改考生、场次、名单、记录，比业务页更“原始”，适合排查数据 |
| 看场次名单 | 场次详情页内联名单，带状态、累计离座、终止原因 |
| 查历史记录 | 核验/监测流水按结果、状态筛选 |

| 不能做 / 要注意 | 说明 |
| --- | --- |
| 不走业务校验 | 后台把 `ExamCandidate.status` 改成 `terminated` 不会自动写终止原因，也不会触发前端提示逻辑 |
| 不替代业务页 | 摄像头核验、监测循环、在座判断只在考生端 `/verify/` |
| 不能改密码明文 | 密码是哈希，改密码用 `manage.py changepassword a` 或后台的密码表单 |

> 不想暴露后台：把 `simpleface/urls.py:7` 那行注释掉即可，业务页面完全不受影响。

---

## 2. 抓拍的“帧率”是不是永久的

### 2.1 它是配置项，不是写死在前端

- 默认 **2 秒一帧**：`simpleface/settings.py:117`
  `EXAM_MONITOR_INTERVAL = int(os.environ.get("EXAM_MONITOR_INTERVAL", 2))`；
- 可以不改代码覆盖：设环境变量 `EXAM_MONITOR_INTERVAL=3` 再启动即可（`settings.py` 全部用 `os.environ.get`）；
- 传递链路：视图把值塞进模板上下文（`faceapp/views/pages.py:46`）→ 模板写入 `window.EXAM_CONFIG` → 前端读 `CFG.interval`（`faceapp/static/js/verify.js:6`）→
  `setInterval(doMonitor, CFG.interval * 1000)`（`verify.js:246`）。

### 2.2 它只在“监测进行中”存在

| 时刻 | 行为 | 代码 |
| --- | --- | --- |
| 进页面 | 不抓拍，只打开摄像头预览 | `verify.js:45` |
| 点“开始监测” | 启动定时器 | `verify.js:246` |
| 点“停止监测” | `clearInterval` | `verify.js:64-66` |
| 累计离座到 30 秒 / 换人 | 收到 `terminated` 后立即停表 | `verify.js:234-246` |
| 关页面 / 刷新 | `beforeunload` 释放摄像头和定时器；刷新后要重新点“开始监测” | `verify.js:275` |

所以它不是“永久在后台跑”的：**没有页面在跑，就没有抓拍**；页面一关，定时器和摄像头都释放。
帧率也不是“每场考试存一份”，是全局配置，所有场次共用；想按场次不同，得给 `ExamSession` 加字段再读它（当前没做）。

### 2.3 那“抓拍的图片和记录”是不是永久的

- **记录**：写进 MySQL（`recognize_log` / `monitor_log`），不会自动过期；
- **图片**：写到磁盘 `media/captures/日期/`、`media/monitor/日期/`、`media/faces/`（`settings.py:102` 的 `MEDIA_ROOT`），也没有自动清理；
- 目前的清理入口只有脚本：`scripts/init_data.py --fresh`、`scripts/seed_demo.py` 会连库带文件一起删；
- 一个已知小瑕疵：页面上的“删除人脸”“删除考生”只删数据库记录，Django 不会自动删磁盘文件，`media/faces/` 里可能留下孤儿图片。
  要严格一致，可以给 `FaceFeature`/`RecognizeLog`/`MonitorLog` 加 `post_delete` 信号统一删文件（当前未加，文档如实标注）。

> 另外，帧率只决定“多久抓一张”，不改变分辨率：摄像头请求 640×480（`verify.js:46`），抓拍按视频实际尺寸画到 canvas，JPEG 质量 0.85（`verify.js:90-94`）。

---

## 3. 有几个数据库

### 3.1 本系统只连 1 个库

```python
# simpleface/settings.py:76-86
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ.get("DB_NAME", "simple_face"),
        "USER": os.environ.get("DB_USER", "root"),
        "PASSWORD": os.environ.get("DB_PASSWORD", "123456"),
        "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("DB_PORT", "3306"),
        "OPTIONS": {"charset": "utf8mb4"},
    }
}
```

- 只有 `default` 一个连接，指向 MySQL 的 **`simple_face`** 库；
- 没有多库路由（无 `DATABASE_ROUTERS`）、没有读写分离、没有 `using()` 切库，代码里搜不到第二个库名；
- 你在 MySQL 里还能看到 `ems`、`ems2`、`mysite2`、`unicom` 等库，那是本机其它项目的，本系统不读不写。

### 3.2 库里有什么（共 16 张表）

| 类别 | 表 |
| --- | --- |
| 业务表（6 张，自己写的） | `person`、`face_feature`、`exam_session`、`exam_candidate`、`recognize_log`、`monitor_log` |
| Django 自带（10 张） | `auth_user`、`auth_group`、`auth_permission`、`auth_user_groups`、`auth_user_user_permissions`、`auth_group_permissions`、`django_admin_log`、`django_content_type`、`django_migrations`、`django_session` |

### 3.3 表之间怎么关联（同一库内的外键）

```text
auth_user 1 ──── 1 person            （Person.user，考生账号绑定）
person    1 ──── * face_feature      （一人一份最新底库，重录会覆盖）
person    1 ──── * exam_candidate    （一个考生可被排进多个场次）
exam_session 1 ── * exam_candidate   （一场考试一份名单）
exam_session 1 ── * recognize_log    （核验记录归属场次）
person    1 ──── * recognize_log     （核验通过时记录是谁）
auth_user 1 ──── * recognize_log     （operator：这条记录是哪个账号操作的）
exam_candidate 1 ─ * monitor_log     （监测流水归属某场某考生）
exam_session 1 ── * monitor_log
```

对应模型：`faceapp/models.py:5`（Person）、`:39`（FaceFeature）、`:59`（ExamSession）、`:109`（ExamCandidate）、`:151`（RecognizeLog）、`:195`（MonitorLog）。

---

## 4. 哪些功能“涉及两个数据库”

分三种理解，分别回答：

### 4.1 严格意义的跨库事务：**没有**

全项目只有一个数据库连接，没有跨库 JOIN、没有分布式事务、没有多数据源切换。
如果答辩被问“怎么保证两个库一致”，答案是：**本系统不存在两个库，所有关联都是同一库内的外键**。

### 4.2 如果指的是“数据库 + 文件系统”两套存储：**有 3 处**

这是本系统真正的“双写”点：一次操作既写 MySQL 一行，又往磁盘落一张图。

| 功能 | 写库 | 落盘 | 代码位置 |
| --- | --- | --- | --- |
| 录入人脸底库 | `face_feature`（含 128 维特征） | `media/faces/xxx.jpg` | `faceapp/views/face.py:45-75`，落盘在 `:69` |
| 身份核验抓拍 | `recognize_log` | `media/captures/YYYYMMDD/capture.jpg` | `faceapp/views/face.py:121-139`，落盘在 `:129` |
| 在座监测抓拍 | `monitor_log` | `media/monitor/YYYYMMDD/monitor.jpg` | `faceapp/utils/exam.py:124-135`，落盘在 `:134` |

数据库里只存**相对路径字符串**（如 `faces/P001.jpg`），图片本体在 `media/` 下；页面通过 `MEDIA_URL=/media/` 访问。
这三处没有事务包裹“写库 + 落盘”：极端情况下可能出现“库里有记录、文件没写成”，目前的兜底只有脚本清理，没有补偿任务。

### 4.3 如果指的是“两张表关联才能完成的功能”：**主要 5 个**

| 功能 | 关联的表 | 代码位置 |
| --- | --- | --- |
| 登录后按角色分流（谁能进哪套界面） | `auth_user` + `person`（`Person.user` 一对一） | `faceapp/views/pages.py:10-21`、`faceapp/utils/access.py:15-51` |
| 考生核验时校验“是否在本场名单” | `person` + `face_feature` + `exam_candidate` + `exam_session` | `faceapp/views/face.py:91-177` |
| 在座监测累计离座 / 自动终止 | `exam_candidate` + `monitor_log`（+`exam_session`） | `faceapp/utils/exam.py:57-121`、`faceapp/views/face.py:182-241` |
| 核验记录列表（姓名、场次、操作账号） | `recognize_log` + `person` + `exam_session` + `auth_user` | `faceapp/views/record.py:11-58` |
| 监测记录列表 / 看板统计 | `monitor_log` + `exam_candidate` + `person` + `exam_session` 聚合 | `faceapp/views/record.py:60-108`、`faceapp/views/stats.py:12` |
| 新增/删除考生自动开号、删号 | `person` + `auth_user` | `faceapp/views/person.py:55-119` |

---

## 5. 配置项一览（都能用环境变量覆盖）

| 配置 | 默认值 | 位置 | 作用 |
| --- | --- | --- | --- |
| `EXAM_MONITOR_INTERVAL` | 2 秒 | `settings.py:117` | 监测抓拍间隔（帧率） |
| `EXAM_ABSENT_LIMIT_SECONDS` | 30 秒 | `settings.py:119` | 累计离座终止阈值 |
| `EXAM_WARN_SECONDS` | 10 秒 | `settings.py:121` | 开始预警的秒数 |
| `EXAM_ROI_MARGIN` | 0.15 | `settings.py:123` | 监控框留边比例（中间 70% 为框内） |
| `FACE_MATCH_THRESHOLD` | 0.40 | `settings.py:110` | 核验通过阈值 |
| `FACE_LOW_THRESHOLD` | 0.50 | `settings.py:111` | 复核带上限（不放行） |
| `FACE_MIN_SIZE` | 80 px | `settings.py:112` | 最小人脸短边 |
| `FACE_MAX_UPLOAD_MB` | 5 MB | `settings.py:113` | 上传图片大小上限 |
| `DB_*` | 见 `.env.local` | `settings.py:79-83` | 数据库连接 |

---

## 6. 代码位置速查

| 想找什么 | 去哪看 |
| --- | --- |
| 六个页面视图、登录分流 | `faceapp/views/pages.py` |
| 核验 / 监测 / 底库接口 | `faceapp/views/face.py` |
| 人脸检测与 1:N 比对 | `faceapp/utils/face.py`（`analyze` / `match`） |
| 监控框判定、累计终止、监测落库 | `faceapp/utils/exam.py`（`judge_state` / `apply_monitor` / `write_log`） |
| 权限装饰器（staff / candidate） | `faceapp/utils/access.py` |
| 六张表结构 | `faceapp/models.py` |
| 后台上架的表与字段 | `faceapp/admin.py` |
| 路由（页面 + 接口 + admin） | `faceapp/urls.py`、`simpleface/urls.py` |
| 前端摄像头、抓拍、监测循环 | `faceapp/static/js/verify.js` |
| 初始化数据 / 演示数据 | `scripts/init_data.py`、`scripts/seed_demo.py` |
| 自测（93 项） | `selftest.py`、`selftest.log` |
| 截图脚本（7 张） | `scripts/capture_screenshots.py` |

---

## 7. 常用命令

```powershell
# 启动
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000

# 重置成干净演示数据（3 名考生 + 2 个场次）
.\.venv\Scripts\python.exe scripts\init_data.py --fresh
.\.venv\Scripts\python.exe scripts\load_face.py P001 photos\P001.jpg
.\.venv\Scripts\python.exe scripts\load_face.py P002 photos\P002.jpg
.\.venv\Scripts\python.exe scripts\load_face.py P003 photos\P003.jpg
.\.venv\Scripts\python.exe scripts\seed_demo.py

# 自测
.\.venv\Scripts\python.exe selftest.py

# 改密码
.\.venv\Scripts\python.exe manage.py changepassword a
```

---

## 8. 一句话总结

后台是 Django 自带的 `/admin/`，靠 `admin.py` 注册六张表、`a` 账号的 staff 权限才进得去；
抓拍帧率是 `settings.py` 里的 2 秒配置（可环境变量覆盖），只在“监测中”由前端定时器驱动，关页面即停；
系统只连 1 个 MySQL 库 `simple_face`，**没有跨库功能**，所谓“两套”是 **MySQL 存记录 + 磁盘 `media/` 存图片**，
涉及底库录入、核验抓拍、监测抓拍三处。
