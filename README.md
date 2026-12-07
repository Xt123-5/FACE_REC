# 驾考理论考场考生身份核验系统（科目一 / 科目四）

一个单进程 Django 应用，面向机动车驾驶人理论考试（**科目一、科目四**）考场，
把“考生身份核验”和“考试过程中是否在座”串成一条闭环：

```text
登录（按身份分流：管理员→管理端，考生→我的考试）
     → 考生打开摄像头 → 抓拍核验身份 → 比对底库 + 校验是否在本场名单
     → 核验通过 → 每 2 秒检测一次考生是否在监控框内 → 累计离座满 30 秒自动终止考试
```

系统包含**六个页面**（`/login/`、`/verify/`、`/sessions/`、`/persons/`、`/records/`、`/dashboard/`）、
**六张业务表**、**七种核验结果**、**六种监测状态**，并保留第 7 章的 S1 多帧识别、S3 阈值实验、S4 Excel 导出。
登录后按账号身份进两套界面：**管理员**只看到管理端页面（看板/场次/考生/记录/后台），
**考生**只看到“我的考试”（核验 + 在座监测），管理端不会出现摄像头画面。

> 本系统只做“身份核验 + 在座/离座这类可见状态判断”，**不判断疲劳、闭眼、打哈欠、低头**等生理状态。
> 早期版本曾挂“疲劳驾驶监测”的名字，但系统从未调用人脸关键点、没有 EAR/MAR/PERCLOS 计算，
> 名不副实，已按需求变更整体改为驾考理论考场方向。

## 目录

- [功能一览](#功能一览)
- [核心判定规则](#核心判定规则)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
- [演示账号与页面](#演示账号与页面)
- [自测与实验](#自测与实验)
- [项目结构](#项目结构)
- [实现说明与已知偏离](#实现说明与已知偏离)
- [常见问题](#常见问题)

## 功能一览

| 模块 | 能力 |
| --- | --- |
| 登录与分流 | 用户名 + 密码；管理员登录落 `/dashboard/` 且看不到核验页，考生登录落 `/verify/` 只做本人核验；未登录统一跳 `/login/`；支持注销 |
| 场次管理 | 新建/查看/删除场次；科目只能是科目一或科目四；维护本场考生名单（单个勾选或全部加入）；重置考生状态 |
| 考生管理 | 准考证号、姓名、驾校/报名点的新增、编辑、删除、分页、搜索；显示底库录入状态；新增考生自动开同名登录账号 |
| 人脸底库 | 上传照片 → 检测唯一人脸 → 提取 128 维特征 → 入库；支持覆盖与删除（仅管理端） |
| 身份核验 | 考生本人打开摄像头 → 抓拍 → 1:N 比对 + 校验是否在本场名单 → 展示姓名/准考证号/驾校/距离/相似度；管理端账号不能调核验接口 |
| 七种结果 | 核验通过、相似度偏低、底库未查询到、未检测到人脸、检测到多张人脸、人脸过小、不在本场名单 |
| 在座监测 | 核验通过后每 2 秒抓拍一次；判断在框内/离座/多人/过远/偏框/换人；画面叠加虚线监控框与状态配色 |
| 自动终止 | 离座类状态累计满 30 秒自动终止本科目考试；中途换人（身份不符）立即终止；终止原因入库 |
| 核验记录 | 分页、按结果筛选、按姓名/准考证号搜索、抓拍缩略图、操作账号、导出 Excel |
| 监测记录 | 分页、按状态筛选、只看违规、抓拍缩略图、累计离座秒数、导出 Excel |
| 统计看板 | 今日核验次数/通过数/违规抓拍/累计终止 + 核验结果分布 + 监测状态分布 + 近 7 天趋势 + 场次概览 |
| S1 多帧 | 连续抓 3 帧，按“同人得票最多”选身份，再取距离最小的胜出帧入库（命令行验证） |
| S3 阈值实验 | 12 张已知 + 8 张未知样本，扫描 0.30–0.60，输出 FAR/FRR/准确率 |
| S4 导出 | 核验记录、监测记录分别导出 Excel，中文表头、文件名与行数可验证 |

## 核心判定规则

### 1. 是否“在监控框内”

摄像头画面按 4:3 采集（640×480）。四周各让出 `EXAM_ROI_MARGIN = 0.15`，
中间 **70%×70%** 的区域为“框内”，页面上以虚线框标出。

判定条件（两条同时满足才算在框内）：

- 人脸框**中心点**落在中间 70% 区域内；
- 人脸框**完整**落在画面内（不贴边、不被裁掉）。

不满足即判 `offset`（偏出监控框），属于离座类状态。

### 2. 监测状态与处理

| 状态 | 触发条件 | 处理 |
| --- | --- | --- |
| `normal` 正常在座 | 人脸唯一、大小达标、中心在框内 | 不累计，虚线框变绿 |
| `absent` 离座/画面无人 | 未检测到人脸 | 累计 +2 秒 |
| `multi_face` 多人入镜 | 检测到 2 张及以上人脸 | 累计 +2 秒 |
| `too_small` 距离过远 | 人脸短边 < 80px | 累计 +2 秒 |
| `offset` 偏出监控区 | 中心出框或人脸不完整 | 累计 +2 秒 |
| `identity_mismatch` 身份不符 | 在框内但比对到的不是本人 | **立即终止**，不累计 |

### 3. 累计与终止

- 每次抓拍按 `EXAM_MONITOR_INTERVAL = 2` 秒计入 `absent_seconds`；
- 累计达到 `EXAM_ABSENT_LIMIT_SECONDS = 30` 秒 → `status = terminated`，
  终止原因写“累计离座 N 秒，超过 30 秒上限”；
- 累计达到 `EXAM_WARN_SECONDS = 10` 秒开始预警，页面显示“剩余 N 秒将自动终止考试”；
- 换人（`identity_mismatch`）不走累计，**当次即终止**，原因写“疑似替考”；
- 已终止的考生再次核验会被拒绝，提示终止原因；如需重考，在“场次管理”里点“重置”。

> 这些参数都在 `simpleface/settings.py` 的“考场监测参数”一节，可用环境变量覆盖，不在代码里散落魔法数字。

## 技术栈

| 组件 | 本项目实际版本 | 用途 |
| --- | --- | --- |
| Python | **3.12.5** | 运行环境（需求文档推荐 3.10，实际使用 3.12） |
| Django | 4.2.16 | Web 框架 |
| MySQL | 8.0.45 | 业务数据与人脸特征 |
| face_recognition | 1.3.0 | 人脸检测 + 128 维特征 |
| dlib-bin | 19.24.6 | Windows 预编译 dlib，避免源码编译 |
| numpy | 1.26.4 | 特征向量计算 |
| Pillow | 10.4.0 | 图片读取与预处理 |
| mysqlclient | 2.2.4 | MySQL 驱动 |
| openpyxl | 3.1.5 | Excel 导出 |
| opencv-python | 4.10.0.84 | 需求文档列出的备选图像处理依赖 |
| Bootstrap | 5.3.3 | 本地静态样式 |
| ECharts | 5.4.3 | 本地统计图表 |

前端依赖全部放在 `faceapp/static/vendor/`，断网也能打开页面与图表。

## 快速开始

以下命令均在项目根目录执行：

```powershell
cd C:\Users\xt333\projects\FACE_REC
```

### 1. 创建虚拟环境并安装依赖

```powershell
D:\python解释器\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Windows 安装要点：

- 使用 `dlib-bin==19.24.6` 的 cp312 预编译 wheel，不需要 Visual Studio C++ 编译环境。
- `face_recognition_models==0.3.0` 仍依赖 `pkg_resources`，因此 `setuptools` 必须锁在 `69.5.1`；
  升级到 82+ 会报 `ModuleNotFoundError: No module named 'pkg_resources'`。

验证：

```powershell
.\.venv\Scripts\python.exe -c "import django, face_recognition, dlib, numpy, MySQLdb, openpyxl; print('ok', django.get_version(), dlib.__version__, numpy.__version__)"
```

### 2. 创建 MySQL 数据库

```sql
CREATE DATABASE simple_face DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 3. 配置本地环境变量

项目根目录新建 `.env.local`（已被 `.gitignore` 忽略，不会提交）：

```ini
DB_NAME=simple_face
DB_USER=root
DB_PASSWORD=你的MySQL密码
DB_HOST=127.0.0.1
DB_PORT=3306
```

`simpleface/settings.py` 会自动读取 `.env.local`；系统环境变量优先，不会被文件覆盖。
数据库密码不写死在代码里，`settings.py` 中的 `123456` 只是需求文档给出的默认值。

### 4. 迁移、初始化账号、考生与场次

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe scripts\init_data.py
```

初始化结果：

- 管理员：`a / a`（登录后落统计看板，可进 `/admin/`）
- 考生：`P001` 张三、`P002` 李四（市中驾校）、`P003` 王五（东兴驾校），**每人一个账号，用户名=准考证号，密码统一 `1`**
- 场次：**12月7日上午科目一场次**（科目一，理论考场 A 区，3 人）、**12月7日下午科目四场次**（科目四，理论考场 B 区，名单为空，用来演示“未排场次”）

> `init_data.py --fresh` 会清空考生、场次、核验/监测记录与抓拍文件后重建，演示前重置用它。
> 想恢复成“有核验、有终止、有记录”的状态，接着跑 `scripts/seed_demo.py`。

### 5. 录入演示人脸底库

当前项目已录入 `P001`、`P002`、`P003` 三条特征（`photos/P001.jpg`、`P002.jpg`、`P003.jpg`）。重新初始化后执行：

```powershell
.\.venv\Scripts\python.exe scripts\load_face.py P001 photos\P001.jpg
.\.venv\Scripts\python.exe scripts\load_face.py P002 photos\P002.jpg
.\.venv\Scripts\python.exe scripts\load_face.py P003 photos\P003.jpg
```

也可以在“考生管理 → 录入人脸”里上传照片，走的是同一个注册接口（`/api/face/register/`）。

### 6. 启动

```powershell
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

或使用封装脚本（自动加载 `.env.local`）：

```powershell
powershell -ExecutionPolicy Bypass -File .\_run.ps1
```

浏览器访问 <http://127.0.0.1:8000/login/>。

> 摄像头必须在 `http://127.0.0.1:8000` 或 `http://localhost:8000` 下使用；直接双击 HTML（`file://`）无法调用摄像头。

### 7. 一次完整的演示流程

**管理端（`a`）**

1. `a` 登录 → 直接落在“统计看板”，顶部导航是管理端五项，**没有摄像头、没有核验框**；
2. 进“场次管理”，左侧是 2 个场次，科目一场次 3 人（1 人已核验、1 人已终止、1 人待核验），科目四场次名单为空；
3. 进“考生管理”，只有 3 名考生，3 条底库都已录入；
4. 进“核验与监测记录”，核验 3 条（1 条通过、2 条失败），监测 15+ 条（P002 离座累计到 30 秒被终止）；
5. 点“导出 Excel”，核对中文表头与行数；
6. 管理端直接访问 `/verify/` 会被重定向回看板，调 `/api/verify/` 会被 403 拒绝。

**考生端（`P001 / 1`）**

1. 考生登录 → 落在“我的考试”，页面只显示本人（张三 / P001 / 科目一 / 理论考场 A 区），没有场次下拉；
2. 点“打开摄像头” → “核验身份” → 显示“身份核验已通过”，以及距离 0.1571、相似度 84.3%、记录编号；
3. 点“开始监测”，面部保持虚线框内 → “正常在座”，进度 0/30；
4. 让画面无人或起身 → 累计离座秒数增长，超过 10 秒开始提示“剩余 N 秒”，满 30 秒自动终止；
5. 已终止的考生再登录会看到“考试已终止”提示条，按钮禁用，需管理员在“场次管理”里重置。

> 用 `P002` 登录会看到“考试已终止”的现成状态（`seed_demo.py` 里跑满了 30 秒）；
> 用 `P003` 登录可以自己试陌生人/无人脸失败；用 `P004` 这类不存在的账号登录会被拒绝。

## 演示账号与页面

账号只有两类，登录后进两套完全不同的界面：

| 账号 | 密码 | 身份 | 登录后落地 | 看得到什么 |
| --- | --- | --- | --- | --- |
| `a` | `a` | 管理员（superuser + staff） | `/dashboard/` | 统计看板、场次管理、考生管理、核验与监测记录、`/admin/` 后台；**看不到摄像头核验框** |
| `P001` | `1` | 考生（张三 / 科目一） | `/verify/` | 只有“我的考试”：本人信息、摄像头、核验、在座监测 |
| `P002` | `1` | 考生（李四 / 科目一，已终止） | `/verify/` | 同上，但显示“考试已终止”与终止原因，按钮禁用 |
| `P003` | `1` | 考生（王五 / 科目一） | `/verify/` | 同上，可自己试失败路径 |

- 考生账号在“新增考生”时自动创建（用户名 = 准考证号，默认密码 `1`），改准考证号会同步改用户名，删除考生会连带删除该非管理账号。
- 密码在 `auth_user` 表里是 pbkdf2 哈希，不存明文；要改密码用 `manage.py changepassword 用户名`。
- 账号（`auth_user`）与考生档案（`person`）是两张表，靠 `Person.user` 一对一绑定；没有绑定档案的普通账号登录后会看到“当前账号没有绑定考生档案”的提示页。

| 页面 | 地址 | 角色 | 说明 |
| --- | --- | --- | --- |
| 登录页 | `/login/` | 所有人 | 登录后按身份自动分流 |
| 我的考试 | `/verify/` | 考生 | 本人信息 → 打开摄像头 → 核验身份 → 开始监测；管理端访问会被重定向 |
| 场次管理 | `/sessions/` | 管理员 | 场次 CRUD、考生名单、添加/移出/重置 |
| 考生管理 | `/persons/` | 管理员 | 新增/编辑/删除/搜索/分页；录入或删除人脸 |
| 核验与监测记录 | `/records/` | 管理员 | 两个标签页：身份核验记录、在座监测记录；筛选、搜索、导出 |
| 统计看板 | `/dashboard/` | 管理员 | 今日四项指标 + 两张分布图 + 近 7 天趋势 + 场次概览 |
| Django 后台 | `/admin/` | 管理员 | 六张表均已注册，可用 `a` 账号查看 |

## 自测与实验

### 全流程自测

```powershell
.\.venv\Scripts\python.exe selftest.py
```

> 注意：`selftest.py` 会先清空 `RecognizeLog` 与 `MonitorLog`，再重建覆盖各种结果的测试记录，
> 并会把 P001 的底库重录成 `photos/P001_2.jpg`；跑完想恢复演示数据，执行
> `load_face.py P001 photos\P001.jpg` 再跑 `scripts/seed_demo.py`。

当前结果：**93 项通过、0 项失败**，详见 `selftest.log`。覆盖：

- 角色分流：管理员五个管理页 200、访问 `/verify/` 重定向回看板、考生四个管理页被拦回 `/verify/`、考生调 `/api/records/` 得 403
- 本人核验：考生只能核验自己，拿别人的脸返回“不在本场名单（仅限本人核验）”；管理端调核验接口被拒
- 七种核验结果（含“不在本场名单”与“已终止考生拒绝核验”）
- 六种监测状态、离座累计、预警倒计时、累计满额终止、换人立即终止、不能监测他人
- 监控框判定的纯函数用例（居中 / 贴边 / 超出画面 / 无人脸 / 多人 / 过小 / 缺尺寸）
- 场次/考生/底库管理：新增考生自动开账号、删除考生连带删账号、重录人脸只留 1 条
- 记录列表、按结果/状态筛选、两份 Excel 导出、统计接口与图表数据
- 监测抓拍图落盘、日志落库、数据完整性

### 演示数据重置

```powershell
.\.venv\Scripts\python.exe scripts\init_data.py --fresh   # 清空并重建：3 名考生 / 2 个场次 / 0 条记录
.\.venv\Scripts\python.exe scripts\load_face.py P001 photos\P001.jpg
.\.venv\Scripts\python.exe scripts\load_face.py P002 photos\P002.jpg
.\.venv\Scripts\python.exe scripts\load_face.py P003 photos\P003.jpg
.\.venv\Scripts\python.exe scripts\seed_demo.py           # P002 跑满 30 秒终止 + P003 两条失败核验
```

`seed_demo.py` 的结果是：核验记录 2 条（P003 未检测到人脸、底库未查询到）、监测记录 15 条（P002 离座 2→30 秒）。

### S3 阈值实验

```powershell
.\.venv\Scripts\python.exe scripts\threshold_sweep.py
```

样本：`experiments/known/` 12 张（P001/P002 各 3 张，P003–P005 各 2 张）；`experiments/unknown/` 8 张（U001–U005 + 3 张高相似未知脸）。结果见 `threshold_sweep.log`：

| 阈值 | FAR | FRR | 准确率 |
| --- | --- | --- | --- |
| 0.30 | 0.00% | 16.67% | 90.00% |
| 0.35 | 0.00% | 16.67% | 90.00% |
| **0.40** | **12.50%** | **8.33%** | **90.00%** |
| 0.45 | 25.00% | 8.33% | 85.00% |
| **0.50** | **37.50%** | **0.00%** | **85.00%** |
| 0.55 | 37.50% | 0.00% | 85.00% |
| 0.60 | 37.50% | 0.00% | 85.00% |

结论：0.40 自动成功可把 0.50 单阈值的 37.5% 误接受压到 12.5%，代价是 8.33% 误拒绝（可让考生重拍）；
0.40–0.50 只作复核带，不自动放行。考场场景对“替考”更敏感，因此没有再上调成功阈值。

### 截图

| 页面 | 文件 |
| --- | --- |
| 登录 | `screenshots/01_login.png` |
| 管理端 · 统计看板（a 登录落地页） | `screenshots/02_admin_dashboard.png` |
| 管理端 · 场次管理 | `screenshots/03_sessions.png` |
| 管理端 · 考生管理 | `screenshots/04_persons.png` |
| 管理端 · 核验记录 | `screenshots/05_records.png` |
| 管理端 · 在座监测记录 | `screenshots/06_monitor_records.png` |
| 考生端 · 我的考试（核验通过 + 监测中） | `screenshots/07_candidate_verify.png` |

截图脚本：

```powershell
# 需要 runserver 已启动，Chrome 以 --remote-debugging-port=9222 启动
.\.venv\Scripts\python.exe scripts\capture_screenshots.py
```

脚本先以 `P001` 登录考生端完成一次真实核验与入座（先截考生页），再用 `a` 登录逐个截管理端页面，
这样看板上的数字包含刚才那次核验。考生端画面用 `canvas.captureStream()` 伪造摄像头，
但**仍然真实走页面自己的“打开摄像头”代码路径**，并真实调用 `/api/verify/`、`/api/monitor/` 写入记录，不是纯前端摆拍。

## 项目结构

```text
FACE_REC/
├── manage.py
├── simpleface/                 # Django 配置
│   ├── settings.py             # MySQL、中文、阈值、监测参数、媒体目录、.env.local 读取
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── faceapp/                    # 唯一业务应用
│   ├── models.py               # Person / FaceFeature / ExamSession / ExamCandidate / RecognizeLog / MonitorLog
│   ├── admin.py
│   ├── urls.py
│   ├── views/
│   │   ├── pages.py            # 六个页面 + 登录后按角色分流
│   │   ├── person.py           # 考生 CRUD（自动开/改/删账号）
│   │   ├── session.py          # 场次与名单
│   │   ├── face.py             # 人脸注册/删除、考生本人核验、在座监测、考生重置
│   │   ├── record.py           # 核验/监测记录列表 + 两份 Excel 导出
│   │   └── stats.py            # 看板统计
│   ├── utils/
│   │   ├── response.py         # 统一 JSON
│   │   ├── access.py           # staff_required / candidate_required / candidate_of
│   │   ├── face.py             # 检测、128 维特征、1:N 比对、七种结果提示语
│   │   └── exam.py             # 监控框判定、离座累计、自动终止、监测日志
│   ├── templates/              # base/login/verify/sessions/persons/records/dashboard（按角色两套导航）
│   ├── static/
│   │   ├── css/app.css         # 含 ROI 虚线框与离座遮罩样式
│   │   ├── js/common.js
│   │   ├── js/verify.js        # 考生单例：摄像头、核验、2 秒监测循环、状态渲染
│   │   ├── js/sessions.js
│   │   ├── js/persons.js
│   │   ├── js/face.js
│   │   ├── js/records.js
│   │   ├── js/dashboard.js
│   │   └── vendor/             # Bootstrap 5.3.3 + ECharts 5.4.3
│   └── migrations/
│       ├── 0001_initial.py
│       ├── 0002_examcandidate_examsession_alter_facefeature_options_and_more.py
│       └── 0003_person_user.py
├── scripts/
│   ├── init_data.py            # 账号 + 3 名考生 + 2 个场次（--fresh 全清重建）
│   ├── seed_demo.py            # 造演示记录：P002 终止 + P003 两条失败核验
│   ├── check_face.py           # 第 1 章单图自检
│   ├── load_face.py            # 命令行录入人脸
│   ├── verify_match.py         # 命令行验证 1:N
│   ├── threshold_sweep.py      # S3
│   ├── prepare_photos.py       # 生成演示照片与同人变体
│   ├── prepare_experiments.py  # 生成阈值实验困难样本
│   └── capture_screenshots.py  # 七张截图（先考生端、后管理端）
├── photos/                     # 演示照片（公开合成头像）
├── experiments/known|unknown/  # S3 样本
├── media/                      # 运行时上传的人脸照、核验抓拍、监测抓拍
├── screenshots/                # 七张截图
├── selftest.py                 # 93 项全流程自测
├── selftest.log
├── threshold_sweep.log
├── requirements.txt
├── .env.local                  # 本地数据库配置（不提交）
├── _run.ps1
├── README.md
└── 需求实现说明.md
```

## 实现说明与已知偏离

完整逐条回答见 [需求实现说明.md](需求实现说明.md)。主要偏离与修正：

1. **方向变更（最重要）**：原需求文档写的是“简易人脸识别系统（疲劳驾驶监测方向）”，但文档第 5 章只做到
   “驾驶员身份识别”，从未要求、也未实现闭眼/打哈欠/低头等疲劳判定。按需求方决定，系统整体改为
   **驾考理论考场（科目一/科目四）考生身份核验**，名字、页面、提示语、数据库全部对齐新方向，
   不再出现“疲劳驾驶”“驾驶员”字样。
2. **页面从 5 个扩为 6 个**：新增“场次管理”（`/sessions/`），原“人脸识别页”改为考生端“我的考试”（`/verify/`）；
   旧地址 `/recognize/` 保留为指向 `/verify/` 的兼容入口。
3. **表从 3 张扩为 6 张**：新增 `ExamSession`（场次）、`ExamCandidate`（本场名单与累计离座）、
   `MonitorLog`（监测流水）；`RecognizeLog` 增加场次外键与“不在本场名单”结果。
4. **识别结果从 6 种扩为 7 种**：增加 `not_in_session`（本场名单里没有这个人），这是考场场景的必要分支。
5. **换人比累计更严**：需求只要求“不在框内累计 N 秒终止”，实现上把“在框内但不是本人”单列为
   `identity_mismatch` 并**立即终止**。理由：替考比离座更严重，等 30 秒没有意义。
6. **监测抓拍全部入库**：正常与违规都写 `MonitorLog`，便于事后倒查；页面默认只看违规，可切换“全部”。
7. **S2 去重放在后端**：连续识别若先调用接口再在前端判断，记录已经落库，无法满足“同一人短时间只记一次”；
   本项目把去重放到后端（`auto=1`）处理。该能力已由“2 秒在座监测”取代为主流程，代码保留在工具层。
8. **S1 全帧失败按真实原因记录**：需求示例固定写 `no_face`；本项目按实际失败类型记录
   `no_face` / `multi_face` / `too_small`。
9. **环境差异**：实际 Python 3.12.5（需求推荐 3.10）；使用 `dlib-bin` + `setuptools==69.5.1`；
   MySQL 实际密码通过 `.env.local` 提供，代码默认值仍按需求为 `123456`。
10. **测试照片为公开合成头像**：`thispersondoesnotexist` 被反爬拦截后改用 `xsgames.co` 合成头像，
    仅用于功能验证，不是真实考生。
11. **健壮性补充**：损坏图片返回“图片无法解析”，非法状态返回“状态不合法”，
    单次监测网络抖动不打断前端循环，均不产生 500。
12. **按角色分两套界面（第二轮改造）**：账号（`auth_user`）通过 `Person.user` 一对一绑定考生档案；
    `is_staff` 的账号只能进管理端，普通账号只能进“我的考试”。
    管理端页面不渲染摄像头，管理员调 `/api/verify/` 直接返回“管理端不参与考生核验”；
    考生只能核验/监测本人，`/api/monitor/` 传别人的 `candidate_id` 会被拒。
13. **演示数据刻意做小**：3 名考生、2 个场次（其中一个名单为空）、3 条底库、3 条核验记录、15 条监测记录，
    避免一屏塞满十几个人看不出重点。

## 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| `ModuleNotFoundError: No module named 'pkg_resources'` | `setuptools` 版本过高；执行 `pip install setuptools==69.5.1` |
| `Access denied for user 'root'@'localhost'` | `.env.local` 的 `DB_PASSWORD` 与实际 MySQL 密码不一致；环境变量优先于文件 |
| 打开摄像头提示权限被拒绝 | 点击地址栏左侧摄像头图标允许；确认没有会议软件占用摄像头 |
| 核验一直提示“相似度偏低” | 光线不足或角度偏差；换正面清晰照片，或先确认该考生已录入底库 |
| 核验提示“不在本场名单” | 该考生没有被加入当前场次；到“场次管理 → 添加考生”里加入 |
| 监测一开始就判“偏出监控框” | 人脸太靠画面边缘；按提示坐正，让面部完整落在虚线框内 |
| 考生被终止后无法再核验 | 设计如此；确需重考请在“场次管理”点该考生的“重置” |
| 页面能开但图表空白 | 检查 `faceapp/static/vendor/echarts.min.js` 是否存在；刷新页面 |
| 管理员登录后看不到摄像头/核验框 | 设计如此：管理端只有看板、场次、考生、记录，核验只给考生本人做 |
| 考生账号密码是多少 | 用户名 = 准考证号（`P001`/`P002`/`P003`），密码统一 `1`，改密码用 `manage.py changepassword` |
| 考生登录提示“没有绑定考生档案” | 该账号不是通过“新增考生”创建的；到考生管理里新建考生，或用 `init_data.py` 重建 |
| `selftest.py` 后记录变少 | 自测会清空核验/监测日志并重建测试记录，属预期行为 |
| 识别距离为 0 或很小 | 测试时使用了与底库完全相同的照片；属正常现象，换一张同人不同照即可 |

---

本项目为课程/演示用简易系统，生产部署前请关闭 `DEBUG`、更换 `SECRET_KEY`、使用独立数据库账号，并在 HTTPS 下运行。
考场真实落地还需接入考试系统、座位号绑定、活体检测与监控视频留存，详见《需求实现说明.md》最后一节。
