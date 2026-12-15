# 二维码传数据项目

> **仅用于授权教学与虚构数据演练**。本项目只使用固定的 300 行 × 5 列虚构订单样例，不接入真实企业数据、不联网上传、不绕过任何设备管控；请仅在授权的教学电脑/工作电脑本地运行。

## 1. 项目简介与范围

本项目演示“离线电脑导出二维码图片文件夹 → 工作电脑上传识别重组 → 直接写入本机 MySQL”的课堂流程：

- **客户端 1（`client1/`）**：Tkinter 离线桌面应用。读取 `.xlsx` 第一个工作表的值语义，按协议编码分帧，逐帧显示二维码，支持第一帧/上一帧/播放暂停/下一帧/末尾循环，一键导出全部 PNG 到唯一子文件夹；可通过 PyInstaller 打包为目录版 exe（`dist\客户端1\客户端1.exe`），目标电脑无需安装 Python。
- **客户端 2（`client2/`）**：FastAPI + 原生 HTML/CSS/JS 本地 Web 应用（仅绑定 `127.0.0.1`）。浏览器选择二维码图片文件夹上传，识别、去重、排序、重组、校验；校验通过后仅在内存暂存结果并返回 `result_id`；用户点击“写入 MySQL”后通过 Windows 凭据管理器读取凭据，覆盖式写入本机 MySQL 并在提交前核对。
- **共享核心（`qrtrans/`）**：与界面/路由解耦的纯 Python 模块：协议编解码、Excel 读取、二维码生成、二维码识别、MySQL 导入、凭据读取。
- **固定样例（`data/订单数据_300行.xlsx`）**：固定种子 `20261215` 生成的 300 行 × 5 列虚构订单（订单编号、客户名称、产品名称、数量、金额），工作表名 `订单数据`，由 `scripts/generate_sample_data.py` 可复现生成。

**明确不做（范围外）**：客户端 2 生成/下载还原 Excel；保留表格样式/公式/合并单元格/多工作表；手机拍摄、视频抽帧、剪映自动化、视频输入、手机扫码 APP；真实企业数据、联网上传、云服务、远程接口；自动推断字段类型或动态建表、账号/权限管理界面、多用户并发、任务队列、任意 SQL 输入；客户端 2 打包 exe；复杂前端框架或构建工具；绕过未经授权的设备管控。

## 2. 环境与依赖

- **Python**：统一使用 uv 虚拟环境 `D:\uv-data\environments\dataqrcode`，解释器 `D:\uv-data\environments\dataqrcode\Scripts\python.exe`（Python 3.14.10）。不要使用系统全局 Python 或其他虚拟环境。
- **Shell**：按环境动态获取新版 PowerShell（`pwsh`）；以下命令在项目根目录 `D:\Python\LangChain\二维码传数据项目` 执行。
- **MySQL**：本机 Windows 服务 `MySQL82`（MySQL 8.2.0），监听 `127.0.0.1:3306`，字符集 `utf8mb4`。
- **凭据**：Windows 凭据管理器条目 `sql-opt-local-mysql`，运行时由 `keyring.get_credential("sql-opt-local-mysql", None)` 读取用户名和密码。**密码不硬编码、不写入配置/日志/响应/前端/版本库**。

### 2.1 安装依赖

依赖已按当前最新稳定版安装并锁定在依赖文件中：

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" -m pip install -r requirements-dev.txt
```

### 2.2 依赖版本与许可证（实际安装版本）

运行时依赖（`requirements.txt`）：

| 依赖 | 版本 | 许可证（包元数据） |
| --- | --- | --- |
| fastapi | 0.168.1 | MIT |
| uvicorn | 0.57.0 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| openpyxl | 3.1.5 | MIT |
| Pillow | 13.0.0 | MIT-CMU（HPND 系） |
| qrcode | 8.2 | BSD |
| zxing-cpp | 3.2.2 | Apache-2.0 |
| PyMySQL | 1.2.4 | MIT |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| keyring | 25.7.0 | MIT |

开发/构建依赖（`requirements-dev.txt`，含 `-r requirements.txt`）：

| 依赖 | 版本 | 许可证 |
| --- | --- | --- |
| pytest | 9.2.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| pyinstaller | 6.22.3 | GPLv2-or-later with special exception（允许打包分发应用） |

说明：使用 MIT 许可的纯 Python `PyMySQL` + `cryptography`（兼容 MySQL 8 `caching_sha2_password`），不使用 `mysql-connector-python`；`qrcode` 仅用于生成，识别使用 `zxing-cpp`。

## 3. 项目目录结构

```text
二维码传数据项目/
├── qrtrans/                      # 共享核心模块
│   ├── protocol.py               # 帧格式、编码分片、解析重组、校验、错误码
│   ├── excel_io.py               # 读取第一个工作表值语义
│   ├── qrcode_gen.py             # 二维码生成与 PNG 导出
│   ├── qrcode_decode.py          # zxing-cpp 识别封装
│   ├── mysql_import.py           # 校验、建库建表、事务覆盖导入、核对
│   └── credentials.py            # keyring 读取 sql-opt-local-mysql
├── client1/app.py                # Tkinter 界面与主流程
├── client2/
│   ├── main.py                   # FastAPI 应用、错误处理、内存 LRU 结果缓存
│   └── static/                   # index.html、app.js、style.css（本地静态资源）
├── data/订单数据_300行.xlsx       # 固定虚构样例
├── scripts/
│   ├── generate_sample_data.py   # 固定种子生成样例
│   └── build_client1.ps1         # 客户端 1 PyInstaller 打包脚本
├── packaging/client1_entry.py    # PyInstaller 入口
├── tests/                        # pytest 自动化测试
├── docs/验收记录.md               # 需求 ID → 测试/证据 → 实际结果
├── output/                       # 运行产物默认输出目录（不入库）
├── requirements.txt / requirements-dev.txt
└── README.md
```

## 4. 固定样例数据

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" scripts\generate_sample_data.py
```

生成 `data\订单数据_300行.xlsx`：单工作表 `订单数据`，第 1 行表头（订单编号、客户名称、产品名称、数量、金额），第 2–301 行为 300 行虚构数据；固定随机种子 `20261215`，每次生成逻辑值完全一致（订单编号 `ORD0001`–`ORD0300`，客户 `虚构客户01`–`虚构客户10`，6 种虚构产品与固定单价，数量 1–20，金额=单价×数量保留两位小数）。

## 5. 二维码协议摘要

- **JSON 数据模型**：`{"schema":"qr-transfer/v1","sheet_name":"订单数据","headers":[...],"rows":[[...],...]}`；序列化参数 `json.dumps(model, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")`。
- **编码管线**：整包校验 `sha256(json_bytes).hexdigest()[:16]` → `zlib.compress(json_bytes, level=9)` → Base64（ASCII）→ 每 300 个 Base64 字符为一帧（最后一帧可不足）→ 帧文本 `QRT1|<index>|<total>|<checksum16>|<base64_chunk>`（`index` 从 1 到 `total`）。
- **二维码图片**：`ERROR_CORRECT_M`、`box_size=8`、`border=4`、RGB PNG；导出文件名 `frame_0001.png`、`frame_0002.png`……四位补零，数量等于总帧数。300×5 样例实际编码为 **11 帧**（最长帧文本 328 字符），整包校验值 `057ad8a48d4bef67`。
- **解码校验**：上传支持 `.png`/`.jpg`/`.jpeg`/`.bmp`/`.webp`（单文件 ≤10MB、最多 200 个文件、总大小 ≤50MB）。可读取但无法识别二维码或识别文本不以 `QRT1|` 开头的图片记警告并忽略；没有任何 `QRT1|` 帧返回 `NO_QR_FOUND`。按帧内 `index` 去重、升序重组（不依赖文件名排序）；缺帧返回 `MISSING_FRAMES` 且 `details.missing` 为升序缺失序号；`total` 不一致/同 index 片段冲突/帧头非法返回 `INVALID_FRAME`；`checksum16` 不一致返回 `MIXED_DATASET`；再依次校验 Base64、zlib 解压、整包 SHA-256、UTF-8/JSON、`schema` 与负载结构。
- **错误响应（客户端 2）**：统一为 `{"error":{"code":"...","message":"中文消息","details":{...}}}`；`details` 恒为 JSON 对象，仅 `MISSING_FRAMES`（`{"missing":[...]}`）与 `VALIDATION_ERROR`（`{"row":int|null,"field":str|null,"reason":str}`）带附加字段；其余为 `{}`；不泄露堆栈、密码或敏感路径。完整错误码/HTTP 状态映射见 `specs/001-qr-data-transfer/contracts/client2-http-api.md` 与需求文档 §7.5。

## 6. 客户端 1：源码运行、操作与打包

### 6.1 源码启动

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" -m client1.app
```

操作步骤：

1. 点击“选择 Excel 文件”，选择 `data\订单数据_300行.xlsx`；界面显示文件名、工作表名、300 行 × 5 列、表头与总帧数（11）。
2. 使用“第一帧”“上一帧”“播放/暂停”“下一帧”切换，界面显示“第 x / 11 帧”；播放约每 800ms 切换，末帧后循环回第一帧；未加载文件前按钮禁用。
3. 点击“导出全部二维码图片”，选择导出基础目录；程序自动创建唯一子目录 `qr_frames_<YYYYMMDD_HHMMSS>`（同秒冲突依次追加 `_2`、`_3`…），保存 `frame_0001.png`…`frame_NNNN.png`，完成后显示保存路径与数量。
4. 加载失败（空工作簿、无数据行、空表头、重复表头、非法单元格值、损坏文件等）会显示明确中文错误，不崩溃，可重新选择文件。导出失败（无权限/不可写等）提示中文错误，不在所选目录之外写入文件。

### 6.2 打包为独立 exe

```powershell
pwsh -NoProfile -File scripts\build_client1.ps1
```

- 产物路径：`dist\客户端1\客户端1.exe`（PyInstaller `--onedir --windowed`，应用名 `客户端1`）。
- 在无 Python 的 Windows 11 x64 机器上，双击 `客户端1.exe` 或在所在目录执行 `.\客户端1.exe` 即可运行。
- 脚本先检查当前 `dataqrcode` 环境中的 Python/PyInstaller 是否可用；若 PyInstaller 不支持当前 Python 版本则停止并提示，不会擅自切换 Python 环境。
- 构建产物 `dist/` 与中间产物 `build/` 已加入 `.gitignore`，按需在本地重新构建。

## 7. 客户端 2：启动、页面操作与 MySQL 入库

### 7.1 启动

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" -m uvicorn client2.main:app --host 127.0.0.1 --port 8000
```

浏览器访问 `http://127.0.0.1:8000/`；健康检查 `GET http://127.0.0.1:8000/api/health` 返回 `{"status":"ok"}`。服务仅绑定回环地址，页面静态资源全部本地化，无外网请求。本轮客户端 2 不打包 exe，需在 `dataqrcode` 环境启动。

### 7.2 页面操作

1. **选择二维码图片文件夹**：使用文件夹选择控件（`webkitdirectory`），页面显示已选图片文件数量。
2. 点击 **“开始识别”**：页面状态依次为“待上传/识别中/识别成功/识别失败”，成功时显示上传文件数、有效帧数/总帧数、去重数量、数据行数/列数、表头、工作表、校验值、`result_id` 以及忽略/警告文件列表；缺帧时突出显示缺失帧序号；不提供生成或下载还原 Excel 的入口。
3. 识别成功后显示“写入 MySQL”区域：说明使用 Windows 凭据管理器条目 `sql-opt-local-mysql`，显示目标库表 `qr_transfer.orders`。点击 **“写入 MySQL”** 后状态变为“导入中/导入成功/导入失败”，成功时展示数据库名、表名、导入行数、核对行数、数量合计、金额合计与核对结果。
4. 识别结果只保存在服务内存的 LRU 缓存（最多 8 条，`result_id` 为 `uuid4().hex`）；被淘汰、不存在或服务重启后调用导入返回 `RESULT_NOT_FOUND`，页面提示重新上传。识别失败不产生 `result_id`，不写数据库。

### 7.3 上传限制与状态

- 单文件 ≤10MB、单次最多 200 个文件、总大小 ≤50MB；空上传、类型不支持、空文件、无法读取/损坏、超限均整批返回 `INVALID_FILE`（400）。
- 可读取但无法识别二维码或无关二维码（非 `QRT1|` 开头）的单张图片记入 `ignored_files` 警告并忽略，不影响完整有效数据集；所有可读取图片均无 `QRT1|` 协议帧时返回 `NO_QR_FOUND`（422）。

### 7.4 MySQL 凭据、配置与导入规则

- **凭据**：仅从 Windows 凭据管理器条目 `sql-opt-local-mysql` 读取；条目缺失、用户名/密码为空或 keyring 调用异常返回 `CREDENTIAL_NOT_FOUND`（500）。无明文回退、不在页面要求输入账号密码。
- **连接配置**（环境变量可覆盖）：

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `QR_MYSQL_HOST` | `127.0.0.1` | MySQL 主机 |
| `QR_MYSQL_PORT` | `3306` | 端口 |
| `QR_MYSQL_DATABASE` | `qr_transfer` | 目标数据库名 |
| `QR_MYSQL_TABLE` | `orders` | 目标表名 |

库名/表名须匹配 `^[A-Za-z0-9_]{1,64}$` 并以反引号引用；所有 SQL 参数化，不拼接用户输入。

- **表结构**（首次导入自动 `CREATE DATABASE IF NOT EXISTS` / `CREATE TABLE IF NOT EXISTS`）：

```sql
CREATE DATABASE IF NOT EXISTS qr_transfer
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS orders (
  order_id       VARCHAR(20)  NOT NULL PRIMARY KEY,
  customer_name  VARCHAR(100) NOT NULL,
  product_name   VARCHAR(100) NOT NULL,
  quantity       INT          NOT NULL,
  amount         DECIMAL(12,2) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

- **导入前校验（先于读取凭据/连接数据库/执行 DDL）**：表头必须精确且仅包含 `订单编号`、`客户名称`、`产品名称`、`数量`、`金额` 五个字段（列顺序不限，按表头名称映射）；逐行校验订单编号非空字符串且 ≤20 且不重复、客户名称/产品名称非空字符串且 ≤100、数量为非负整数（不接受布尔值）、金额为可解析的最多两位小数非负数（`Decimal` 处理）。不通过返回 `VALIDATION_ERROR`（422），`details` 含 `row`（数据行号从 1 开始，表头错误为 `null`）、`field`、`reason`，且不执行任何数据库操作。
- **事务与核对**：建库建表在导入事务前执行，不随事务回滚；建库建表成功但后续失败时允许保留本次新建且无数据的空库/空表，已存在库表及其原有数据保持不变，不自动删库或删表。事务内执行 `DELETE FROM <table>` + 参数化 `executemany` 批量插入，并在提交前核对目标表行数与 `SUM(quantity)`、`SUM(amount)` 等于重组数据计算值；任一步失败回滚并返回 `DB_IMPORT_FAILED`（500）。重复导入为幂等覆盖（仍为 300 行）。连接失败返回 `DB_CONNECTION_FAILED`（503）。
- **安全**：密码与完整凭据不打印、不记录日志、不返回前端/响应、不提交版本库；响应不包含堆栈或敏感路径。

## 8. 自动化测试

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" -m pytest -q
```

测试套件覆盖：

| 测试文件 | 覆盖内容 |
| --- | --- |
| `tests/test_protocol.py` | 往返一致、中文/空值/数值/布尔/大字段、分片、去重、乱序、缺帧 `missing`、`MIXED_DATASET`、帧头/总数/冲突、Base64/zlib/校验/JSON/schema/负载结构错误 |
| `tests/test_excel_io.py` | 300×5 样例逻辑值、固定种子确定性、空工作簿/空表头/重复表头/非法单元格/额外列/损坏文件 |
| `tests/test_qr_roundtrip.py` | 样例全部 PNG 导出命名/唯一目录/识别 100%、逐单元格重组一致、不可读/空白图片 |
| `tests/test_client2_api.py` | 健康检查、页面与静态资源、完整/乱序/重复/缺帧/混入/警告忽略/非法文件/各类帧错误、统一错误结构与 `details`、LRU 淘汰、导入校验不触库、凭据缺失、连接失败不泄露密码、导入失败映射、导入成功响应字段 |
| `tests/test_mysql_import.py` | **真实本机 MySQL + keyring 凭据**：独立测试库首次建库建表、300 行/汇总/中文核对、幂等覆盖、列顺序无关、凭据模块 mock、校验失败零数据库操作、DDL 后失败回滚与空库空表保留、已有数据失败回滚保持、不兼容表不删表且数据保留、非法标识符拒绝、表名环境变量覆盖 |

真实 MySQL 集成测试安全护栏：`QR_MYSQL_TEST_DATABASE`（默认 `qr_transfer_test`）必须匹配 `^[A-Za-z0-9_]+_test$` 且不是 `qr_transfer`，否则显式 skip 并打印原因、不执行清理；每个测试前后仅删除该隔离测试库，绝不触碰课堂演示库 `qr_transfer` 或其他业务库。凭据/MySQL 临时不可用时测试会显式 skip 并说明原因，但交付验收时已在当前机器实际跑通（见 `docs/验收记录.md`）。

## 9. 已知限制与说明

- 客户端 2 按需求不打包 exe，需在 `dataqrcode` 环境用 uvicorn 启动；单用户、本机顺序操作，无并发多用户/持久化结果队列；识别结果仅存内存（最多 8 条），服务重启或淘汰后失效。
- 不生成、不下载还原 Excel；不保留表格样式、公式、合并单元格、多工作表，只读取第一个工作表的值语义。
- 日期/日期时间按单元格格式区分：零点且格式不含时间标记的日期输出 `YYYY-MM-DD`，含时间格式输出 `YYYY-MM-DDTHH:MM:SS`；仅支持字符串、整数、浮点数、布尔、空值及日期/时间转换，拒绝 `NaN`/`Infinity`。
- 客户端 1 本机已验证源码逻辑冒烟、导出与 exe 启动窗口；**在未安装 Python 的 Windows 11 x64 机器上由教师/用户课前双击与完整交互复核**属于交付说明中的待复核项（受当前环境限制无法在本机模拟无 Python 机器）。
- PyInstaller 打包依赖当前 `dataqrcode` 环境的 Python 3.14.10 与 PyInstaller 6.22.3；如环境变更导致不兼容，构建脚本会停止提示，不擅自切换环境。
- 客户端 2 测试使用 FastAPI TestClient（`httpx`），当前会出现 `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated` 警告，不影响测试结果。

## 10. 数据与授权边界

- 全部数据为固定种子生成的虚构订单数据，不含真实公司、姓名、金额或敏感信息。
- 客户端 1 不监听端口、不联网、不访问数据库；客户端 2 仅绑定 `127.0.0.1`、无外网请求；本机 MySQL 连接仅用于授权教学演示。
- 凭据仅经 Windows 凭据管理器运行时读取；严禁在命令、日志、文档、响应、前端或版本库中写入/打印数据库密码。
- 本项目不提供任何绕过设备管控或访问未授权系统的功能；所有运行均在授权的教学电脑/工作电脑本地完成。

## 11. 验收记录

完整的需求映射、测试证据、性能实测、异常与安全审计及已知/未完成项见 `docs/验收记录.md`。
