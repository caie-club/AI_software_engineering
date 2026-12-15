# Implementation Plan: 二维码传数据

**Branch**: `001-qr-data-transfer` | **Date**: 2026-12-15 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-qr-data-transfer/spec.md`

## Summary

在单仓库中实现共享核心模块 `qrtrans` 与两个独立客户端：客户端 1 离线读取 300 × 5 虚构订单 `.xlsx`，生成并导出二维码图片文件夹，打包为免 Python 的 Windows x64 exe；客户端 2 在本地浏览器上传图片文件夹，识别、重组、校验并暂存结果，经预置凭据事务覆盖写入本机 MySQL。

行为与字段以 `二维码传数据项目需求文档.md` 为准；本计划只记录实现结构、关键决策与验证方式，细节见 `research.md`、`data-model.md`、`contracts/`、`quickstart.md`，不重复需求文档已有内容。

## Technical Context

**Language/Version**: Python 3.14.10，固定使用 uv 虚拟环境 `D:\uv-data\environments\dataqrcode`（解释器 `D:\uv-data\environments\dataqrcode\Scripts\python.exe`）。

**Primary Dependencies**:
- 运行时（`requirements.txt`）：`fastapi`、`uvicorn`、`python-multipart`、`openpyxl`、`Pillow`、`qrcode`、`zxing-cpp`、`PyMySQL`、`cryptography`、`keyring`；按需求文档 §4 使用最新稳定版并将实际版本写入依赖文件，不使用 `mysql-connector-python`。
- 开发/构建（`requirements-dev.txt`）：`-r requirements.txt`、`pytest`、`httpx`、`pyinstaller`。

**Storage**: 本机 MySQL 8.2.0（Windows 服务 `MySQL82`，`127.0.0.1:3306`），默认库表 `qr_transfer.orders`、字符集 `utf8mb4`，库表名支持环境变量覆盖；凭据运行时经 `keyring` 读取 Windows 凭据管理器条目 `sql-opt-local-mysql`。客户端 2 另维护服务内存结果缓存（LRU，最多 8 条）。

**Testing**: `pytest`；客户端 2 API 用 `fastapi.testclient.TestClient` / `httpx`；真实本机 MySQL 集成测试使用独立测试库（`QR_MYSQL_TEST_DATABASE` 默认 `qr_transfer_test`，须匹配 `^[A-Za-z0-9_]+_test$` 且禁止为演示库 `qr_transfer` 或其他非测试库，否则显式跳过并说明原因、不清理）并在测试后仅清理该测试库中测试创建的表/对象（若测试库由测试新建，可在结束时删除该测试库），绝不触碰其他数据库；GUI 仅做必要手工冒烟（见需求文档 §11）。

**Target Platform**: Windows 11 x64；客户端 1 打包为独立目录版 exe（目标机无需安装 Python），客户端 2 在 `dataqrcode` 环境用 uvicorn 启动、浏览器访问。

**Project Type**: 单仓库多组件：共享纯 Python 库 + 桌面 GUI（客户端 1）+ 本地 Web 服务及原生前端（客户端 2）。

**Performance Goals**: 300 × 5 样例读取并编码 ≤10 秒；导出全部 PNG ≤10 秒；客户端 2 识别重组约 15 张图片 ≤15 秒；MySQL 导入 ≤5 秒（不含首次建库）。

**Constraints**: 仅授权教学/工作电脑与虚构数据；客户端 1 不联网、不监听端口、不访问数据库；客户端 2 仅绑定 `127.0.0.1`、无外网请求、静态资源本地化且本轮不打包 exe；上传限制单文件 ≤10MB、单次 ≤200 文件、总大小 ≤50MB；结果仅存内存且不生成或下载 Excel；密码、堆栈与敏感路径不得外泄；SQL 参数化且写库事务化；建库建表在导入事务前执行，失败可保留新建空库/空表且不自动删库表；不增删范围；不得擅自引入需求文档未列依赖，`zxing-cpp` 失败时按需求文档 §4 评估 `opencv-python-headless` 并同步依赖文件、README、许可证与验收记录。

**Scale/Scope**: 单用户、本机顺序操作；固定样例 300 行 × 5 列；每批约 10–15 张二维码图片。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 原则 / 约束 | 结果 | 核对说明 |
| --- | --- | --- |
| I. 环境与依赖可复现 | 通过 | 固定 `dataqrcode` 环境与动态获取的 `pwsh`；依赖版本与许可证落入依赖文件/文档；代码不写死本机绝对路径 |
| II. 本地虚构数据与凭证保密 | 通过 | 仅虚构数据、仅回环通信；客户端 1 离线；密码仅由 `keyring` 运行时读取且不落日志/响应/前端/版本库；SQL 参数化；测试用独立测试库 |
| III. 需求文档唯一依据并严守范围 | 通过 | 模块、目录、依赖、协议均按需求文档 §4–§9；不做范围外功能；打包工具不兼容时停下请用户确认 |
| IV. 核心逻辑独立可测且验证后交付 | 通过 | 业务逻辑集中在 `qrtrans`，与界面/路由解耦；pytest 覆盖核心与真实 MySQL 集成；交付前实际跑通并留验收记录 |
| 技术与架构约束 | 通过 | 两客户端共享核心模块；数据写入先校验、事务内执行、失败回滚；测试与数据生成确定可复现 |

Phase 1 设计后复核：上述检查仍全部通过，无违规项，无需填写复杂度豁免。

## Architecture & Module Boundaries

| 模块 / 文件 | 职责 |
| --- | --- |
| `qrtrans/protocol.py` | 帧编解码、分片、重组、去重、缺帧/混入/冲突校验、校验和与 JSON 结构校验、统一错误类型 |
| `qrtrans/excel_io.py` | 第一个工作表值语义读取、表头/单元格校验、日期时间 ISO 化 |
| `qrtrans/qrcode_gen.py` | 按需求文档 §7.3 生成二维码图、导出目录与文件名 |
| `qrtrans/qrcode_decode.py` | `zxing-cpp` 识别封装与无法识别分类 |
| `qrtrans/mysql_import.py` | 表头/逐行校验、MySQL 连接与首次建库建表、事务覆盖写入、提交前核对与错误映射 |
| `qrtrans/credentials.py` | `keyring` 读取预置凭据与缺失/异常判定 |
| `client1/app.py` | Tkinter 界面、状态机、播放/切换、导出调用、中文提示 |
| `client2/main.py` | FastAPI 应用、路由、静态资源、统一错误处理、内存结果缓存 |
| `client2/static/` | 原生中文页面与状态展示 |
| `scripts/generate_sample_data.py`、`data/订单数据_300行.xlsx` | 固定样例数据生成与产物 |
| `packaging/client1_entry.py`、`scripts/build_client1.ps1` | PyInstaller 目录版打包入口与构建脚本 |
| `tests/` | 协议、Excel、二维码往返、客户端 2 API、真实 MySQL 集成测试 |

**关键流程**

1. **样例生成**：固定种子 → 单个工作表 300 行 × 5 列虚构订单 → `data/订单数据_300行.xlsx`（需求文档 §6）。
2. **客户端 1 编码导出**：选择 `.xlsx` → `excel_io.read_workbook` → `protocol.encode_frames` → `qrcode_gen` 生成二维码帧 → 界面显示/播放 → 导出唯一 `qr_frames_<时间戳>` 目录与 `frame_0001.png` 等（需求文档 §7、§8）。
3. **客户端 2 上传识别**：浏览器选择文件夹 → 校验数量/大小/类型/文件可读性 → 逐张识别（可读取但无法识别或无关二维码记警告忽略） → `protocol` 重组/去重/排序/校验 → 摘要展示并存入内存结果缓存，不发结果文件、不写库（需求文档 §7.4、§9.1）。
4. **客户端 2 数据库导入**：按结果标识取缓存结果 → 表头与逐行校验 → `credentials` 取凭据 → 不指定默认数据库连接 MySQL → 校验库名/表名标识符并执行 `CREATE DATABASE IF NOT EXISTS`、切换/使用目标库 → 执行 `CREATE TABLE IF NOT EXISTS`（事务前执行，失败可保留新建空库/空表，不自动删库表） → 事务内清空目标表、批量参数化插入并在提交前核对汇总 → 提交或回滚 → 返回统一结果/错误（需求文档 §9.1–§9.3、`contracts/client2-http-api.md`）。
5. **打包**：先确认 PyInstaller 支持当前 Python 3.14.10；若支持则运行 `scripts/build_client1.ps1` 产出 `dist/客户端1/客户端1.exe`，否则按需求文档 A-F11 停下请用户确认，不切换环境。

## Requirement Coverage

| 需求 | 落地模块 / 产物 | 验证方式 |
| --- | --- | --- |
| FR-001 | `scripts/generate_sample_data.py`、`data/订单数据_300行.xlsx` | `test_excel_io.py` 校验 300 × 5 与固定规则；`quickstart.md` 步骤 1 |
| FR-002、FR-003 | `qrtrans/protocol.py`、`qrtrans/qrcode_decode.py`、`client2/main.py` | `test_protocol.py`、`test_qr_roundtrip.py`、`test_client2_api.py`：乱序/重复/缺帧/混入/非法负载/无法读取或损坏拒绝/警告忽略 |
| FR-004–FR-009 | `qrtrans/excel_io.py`、`qrcode_gen.py`、`client1/app.py`、打包入口/脚本 | `test_excel_io.py`、`test_qr_roundtrip.py`、GUI 冒烟、`quickstart.md` 步骤 3/7 |
| FR-010–FR-013 | `client2/main.py`、`client2/static/`、`protocol.py` | `test_client2_api.py`：健康检查、上传摘要、缺帧/无法读取或损坏文件拒绝与警告边界、统一错误 `details`、结果过期/缓存淘汰、无 Excel 下载入口 |
| FR-014–FR-018 | `qrtrans/credentials.py`、`mysql_import.py`、`client2/main.py` | `test_mysql_import.py`（隔离测试库与安全护栏、首次建库、幂等、校验失败不写库、回滚与建库建表副作用边界、核对）；API mock/校验测试（含统一错误 `details`） |
| FR-019–FR-020 | 统一错误类型与处理器、`client2/main.py`、`qrtrans/credentials.py` | API 统一错误结构断言（含框架级错误）、日志与响应无密码审查、仅回环绑定冒烟、中文提示检查 |
| FR-021 | `requirements*.txt`、`README.md`、`docs/验收记录.md`、`tests/` | pytest 全部通过、真实 MySQL 集成与端到端验收记录、打包冒烟记录 |
| SC-001–SC-008 | 全流程与交付文档 | `quickstart.md` 验收步骤与 `docs/验收记录.md` 对应证据 |

## Project Structure

### Documentation (this feature)

```text
specs/001-qr-data-transfer/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── client2-http-api.md
│   └── artifact-handoff.md
├── checklists/requirements.md
└── tasks.md              # 由 /speckit.tasks 生成
```

### Source Code (repository root)

```text
qrtrans/                      # 共享纯 Python 核心模块
├── __init__.py
├── protocol.py
├── excel_io.py
├── qrcode_gen.py
├── qrcode_decode.py
├── mysql_import.py
└── credentials.py
client1/
├── __init__.py
└── app.py                    # Tkinter 界面与主流程
client2/
├── __init__.py
├── main.py                   # FastAPI 应用与结果缓存
└── static/                   # index.html、app.js、style.css
data/
└── 订单数据_300行.xlsx
scripts/
├── generate_sample_data.py
└── build_client1.ps1
packaging/
└── client1_entry.py
tests/
├── conftest.py
├── test_protocol.py
├── test_excel_io.py
├── test_qr_roundtrip.py
├── test_client2_api.py
└── test_mysql_import.py
docs/                         # 验收记录等
output/                       # 运行产物默认输出（不入库）
requirements.txt
requirements-dev.txt
.gitignore
README.md
```

**Structure Decision**: 严格采用需求文档 §5.3 的单仓库结构；核心业务只放在 `qrtrans`，客户端只做界面/路由编排；不新增范围外目录、框架或构建工具。

## Complexity Tracking

无违规项，无复杂度豁免。
