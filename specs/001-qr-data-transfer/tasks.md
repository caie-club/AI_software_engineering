# 任务清单：二维码传数据

**输入**：`/specs/001-qr-data-transfer/` 下的设计文档

**前置文档**：plan.md、spec.md、research.md、data-model.md、contracts/、quickstart.md

**测试说明**：spec.md 的 FR-021 与需求文档 §11 要求自动化测试和真实 MySQL 集成测试，因此包含测试任务。

**组织方式**：按用户故事分阶段，保证每个故事可独立实现和验证。

## 格式：`[ID] [P?] [Story] 描述`

- **[P]**：可并行执行（不同文件、无未完成依赖）
- **[Story]**：所属用户故事（US1、US2、US3）
- 描述必须包含确切文件路径

## 路径约定

单仓库结构：共享包 `qrtrans/`、客户端 `client1/` 与 `client2/`、根目录 `tests/`，与 plan.md 一致。

## 阶段 1：环境搭建（共享基础设施）

**目的**：初始化项目并生成固定样例数据

- [x] T001 创建项目骨架与包初始化文件：`qrtrans/__init__.py`、`client1/__init__.py`、`client2/__init__.py`，以及 `client2/static/`、`data/`、`scripts/`、`packaging/`、`tests/`、`docs/`、`output/` 目录（FR-021；plan.md 项目结构）
- [x] T002 创建 `requirements.txt` 与 `requirements-dev.txt`，按需求文档 §4 和 plan.md 技术上下文列出运行时与开发依赖（FR-021）
- [x] T003 使用 `D:\uv-data\environments\dataqrcode\Scripts\python.exe` 安装 `requirements-dev.txt` 中的依赖，将实际安装版本固定写入 `requirements.txt` 与 `requirements-dev.txt`（FR-021；plan.md 技术上下文）
- [x] T004 [P] 在现有 `.gitignore` 基础上更新（保留原有 `prompt.txt` 规则），按需求文档 §12 追加忽略缓存、构建产物、`output/` 与临时测试/导出文件，保留源码、样例、文档与测试（FR-021）
- [x] T005 按需求文档 §6 在 `scripts/generate_sample_data.py` 实现固定虚构样例生成并产出 `data/订单数据_300行.xlsx`；遵循 `data-model.md §1` 的 `订单工作簿` 与 `TransferPayload` 约束（FR-001）

---

## 阶段 2：基础核心（阻塞前置）

**目的**：完成用户故事共用的协议核心与测试固件

- [x] T006 在 `qrtrans/protocol.py` 实现负载序列化、帧生成、统一错误类型与协议错误码（需求文档 §7.1–§7.2、§7.5，`contracts/client2-http-api.md`，research D-002/D-003），遵循 `data-model.md §1 TransferPayload` 与 `§2 数据帧`（FR-002）
- [x] T007 在 `qrtrans/protocol.py` 实现帧解析、重组、去重、排序、缺帧/混入/冲突校验与负载校验（含 `total` 不一致→`INVALID_FRAME`、`checksum16` 不一致→`MIXED_DATASET`、同 `index` 不同片段冲突→`INVALID_FRAME`、帧头字段格式校验），遵循需求文档 §7.4–§7.5、`contracts/client2-http-api.md` 与 `data-model.md §1–§2`（FR-002、FR-003）
- [x] T008 [P] 在 `tests/conftest.py` 创建共享 pytest 固件：样例工作簿路径、临时目录，以及 MySQL 隔离测试库环境（`QR_MYSQL_TEST_DATABASE` 默认 `qr_transfer_test`，校验 `_test` 结尾并拒绝演示库/其他业务库，不符合时显式跳过并打印原因且不清理）（plan.md 测试策略、research D-010）（FR-021）
- [x] T009 在 `tests/test_protocol.py` 编写协议单元测试，覆盖往返、中文/空值/数值/布尔/大字段、乱序重组、重复帧去重、缺帧与 `missing` 列表、`MIXED_DATASET`、帧头字段格式、`total` 不一致、同 `index` 冲突、非法 Base64、损坏压缩数据、校验不一致、非法 JSON、错误 schema 与负载结构（`UNSUPPORTED_SCHEMA`/`INVALID_PAYLOAD`）等需求文档 §11.1 全部路径（FR-002、FR-003）

**检查点**：公共协议核心就绪，可以开始用户故事。

---

## 阶段 3：用户故事 1 - 离线电脑读取样例并导出二维码帧（优先级 P1，最小可用版本）

**目标**：客户端 1 离线读取固定样例，显示并切换二维码帧，导出完整 PNG 文件夹，并可打包为独立 Windows 程序。

**独立测试**：单独启动客户端 1，选择样例并导出到临时目录，核对界面信息、帧控制、导出图片数量与命名，以及打包 exe 可启动。

### 用户故事 1 的测试

- [x] T010 [P] [US1] 在 `tests/test_excel_io.py` 编写 Excel/样例测试，覆盖固定样例与非法工作簿/表头/单元格/日期/错误路径，遵循 `data-model.md §1`（需求文档 §11.1；FR-001、FR-004）

### 用户故事 1 的实现

- [x] T011 [P] [US1] 在 `qrtrans/excel_io.py` 实现工作簿读取与校验（需求文档 §7.1、research D-005），遵循 `data-model.md §1 TransferPayload`（FR-004）
- [x] T012 [P] [US1] 在 `qrtrans/qrcode_gen.py` 实现二维码图片生成与导出目录/文件辅助（含同秒冲突目录追加 `_2`、`_3`…规则；需求文档 §7.3、§8.1 A-F05、`contracts/artifact-handoff.md`），遵循 `data-model.md §2 数据帧`（FR-007）
- [x] T013 [P] [US1] 创建 PyInstaller 入口 `packaging/client1_entry.py` 与构建脚本 `scripts/build_client1.ps1`（需求文档 §8.1 A-F11、research D-009），包含 Python/PyInstaller 兼容性预检（不支持时停止并输出原因，不切换环境）（FR-008）
- [x] T014 [US1] 在 `client1/app.py` 实现 Tkinter 界面与流程编排，串联 `qrtrans/excel_io.py`、`qrtrans/protocol.py`、`qrtrans/qrcode_gen.py`（需求文档 §8、spec.md 用户故事 1、plan.md），遵循 `data-model.md §1–§3`（FR-004–FR-009）
- [x] T015 [US1] 运行 `tests/test_excel_io.py`；按 quickstart.md 步骤 3、7 验证源码启动、样例加载与临时目录导出（记录读取编码与导出耗时），用 `scripts/build_client1.ps1` 构建 `dist/客户端1/客户端1.exe` 并做启动冒烟；结果记入 `docs/验收记录.md`（FR-001、FR-004–FR-008；SC-001、SC-007）

**检查点**：用户故事 1 可独立运行与测试，作为最小可用版本增量。

---

## 阶段 4：用户故事 2 - 工作电脑上传二维码文件夹并还原校验数据（优先级 P2）

**目标**：客户端 2 在本机运行，接收上传的二维码图片文件夹，识别、重组并校验负载，展示摘要与 `result_id`，不生成 Excel。

**独立测试**：上传 US1 导出的完整文件夹，核对摘要为源样例数据且无警告；再验证乱序/重复上传成功与缺帧失败，全程不访问数据库。

### 用户故事 2 的测试

- [x] T016 [P] [US2] 在 `tests/test_qr_roundtrip.py` 编写二维码往返测试：使用 `qrtrans/qrcode_gen.py` 将样例全部帧生成到临时目录，再用项目解码器逐张识别并验证重组结果与源数据一致，遵循 `data-model.md §2`（需求文档 §11.1；FR-002、FR-003；SC-002）
- [x] T017 [P] [US2] 在 `tests/test_client2_api.py` 编写客户端 2 API 契约测试，覆盖 `GET /`、`GET /api/health`、`POST /api/decode` 乱序/重复上传仍成功与成功摘要字段定义示例（含重复帧计数）、警告、统一错误结构与各错误码 `details`（含框架级错误）、上传限制、损坏/无法读取文件拒绝与可读取但无法识别/无关二维码警告忽略边界、帧头/总帧数/checksum/同 `index` 冲突校验、缓存淘汰后旧 `result_id` 失效及无 Excel 入口场景（`contracts/client2-http-api.md`、spec.md 用户故事 2、需求文档 §11.1；FR-003、FR-010–FR-013、FR-019）

### 用户故事 2 的实现

- [x] T018 [P] [US2] 在 `qrtrans/qrcode_decode.py` 基于 `zxing-cpp` 实现图片二维码识别封装，区分无法读取/损坏文件与可读取但无法识别二维码；若安装或识别失败按 research D-004 与需求文档 §4 评估备选方案并同步依赖/文档（需求文档 §7.3–§7.4、research D-004、`contracts/client2-http-api.md`）（FR-003、FR-011）
- [x] T019 [P] [US2] 在 `client2/main.py` 实现 FastAPI 应用骨架：回环监听默认值、静态页面、`GET /`、`GET /api/health`、业务与框架级统一错误处理及保存在 `app.state` 的最多 8 条内存 LRU 结果缓存（`contracts/client2-http-api.md`、plan.md、research D-006/D-008），遵循 `data-model.md §3 识别结果`（FR-010、FR-013、FR-019）
- [x] T020 [P] [US2] 在 `client2/static/index.html`、`client2/static/app.js`、`client2/static/style.css` 构建原生中文页面：标题与说明“二维码传数据 - 客户端 2（教学演示，仅虚构数据）”、文件夹选择、已选文件数、“开始识别”、状态（待上传/识别中/识别成功/失败）、摘要字段（上传文件数、有效帧数/总帧数、去重数量、行数/列数、表头、`result_id`）、忽略/警告列表、展示 `error.message` 且缺帧时醒目列出 `details.missing` 序号、无 Excel 下载入口（需求文档 §9.4、`contracts/client2-http-api.md`）（FR-011–FR-013、FR-019）
- [x] T021 [US2] 在 `client2/main.py` 实现 `POST /api/decode`：按契约校验 multipart `files` 并区分损坏/无法读取文件拒绝与可读取但无法识别/无关二维码警告忽略，串联识别、重组、警告收集、按契约定义计算 `uploaded_files`/`valid_frames`/`total_frames`/`duplicate_frames`/`ignored_files` 等字段、摘要构建与结果缓存，覆盖帧头/冲突/统一错误 `details` 结构（`contracts/client2-http-api.md`、plan.md 关键流程 3、`data-model.md §2–§3`）（FR-003、FR-010–FR-013、FR-019）
- [x] T022 [US2] 运行 `tests/test_qr_roundtrip.py` 与 `tests/test_client2_api.py`，确认不存在生成或下载 Excel 的路径，并按 quickstart.md 步骤 4 将识别证据与识别重组耗时（SC-003）记入 `docs/验收记录.md`（FR-012、FR-013；SC-002、SC-003）

**检查点**：用户故事 2 可用 US1 产出验证，并可在不接触数据库的情况下独立测试。

---

## 阶段 5：用户故事 3 - 将校验结果写入本机数据库并核对（优先级 P3）

**目标**：客户端 2 使用本机预置凭据将校验通过的结果写入本机 MySQL，支持写入前校验、原子覆盖、幂等与导入后核对。

**独立测试**：识别成功后触发写入，核对页面反馈与数据库查询结果为完整数据、汇总一致且重复导入幂等；验证校验失败与异常路径不产生写入。

### 用户故事 3 的测试

- [x] T023 [P] [US3] 在 `tests/test_mysql_import.py` 编写真实 MySQL 集成测试，使用隔离测试库（`QR_MYSQL_TEST_DATABASE`，遵守 `_test` 结尾与拒绝演示库/其他业务库的安全护栏）并在结束后仅清理该测试库中测试创建的表/对象（测试库由测试新建时可删除该测试库）（需求文档 §11.1、research D-010）：验证首次建库、首次导入行数/汇总/中文值、重复导入幂等、校验失败不写库且不执行 DDL、写入/核对失败回滚且原有表数据不变、建库建表后失败可保留新建空库/空表且不自动删库表、SQL 安全；遵循 `data-model.md §4 订单记录`（FR-015–FR-018；SC-004、SC-005）
- [x] T024 [P] [US3] 扩展 `tests/test_client2_api.py`，用 mock 或校验拦截覆盖导入接口的结果不存在/已淘汰、校验失败（断言 `details` 的 `row`/`field`/`reason`，并断言不读取凭据、不连接数据库、不执行建库建表或写入）、凭据缺失/读取异常、数据库错误路径与统一错误 `details` 结构，以及 mock 成功导入时 200 响应字段（`database`、`table`、`imported_rows`、`verified_rows`、`sum_quantity`、`sum_amount`、`verified`）（需求文档 §11.1、`contracts/client2-http-api.md`）（FR-013–FR-019）

### 用户故事 3 的实现

- [x] T025 [P] [US3] 在 `qrtrans/credentials.py` 按 research D-008 与 `data-model.md §5 数据库凭据` 实现凭据读取封装（含 `keyring` 条目缺失/空值/调用异常统一映射 `CREDENTIAL_NOT_FOUND` 且不泄露原始异常）（FR-014、FR-018、FR-020）
- [x] T026 [P] [US3] 在 `qrtrans/mysql_import.py` 实现表头映射与逐行校验，遵循 `data-model.md §4 订单记录`（需求文档 §9.1）；校验须在读取凭据、连接数据库与建库建表前完成（FR-015、FR-016）
- [x] T027 [US3] 在 `qrtrans/mysql_import.py` 实现 MySQL 连接（先不指定默认数据库连接，校验库表标识符并反引号引用）、首次建库建表（`CREATE DATABASE IF NOT EXISTS` → 切换/使用目标库 → `CREATE TABLE IF NOT EXISTS`）与事务覆盖导入（含提交前核对与失败回滚），持久化并校验 `data-model.md §4 订单记录`（需求文档 §9.1、`contracts/client2-http-api.md`、research D-007/D-008）（FR-017、FR-018）
- [x] T028 [US3] 在 `client2/main.py` 实现 `POST /api/results/{result_id}/import-mysql`，串联结果查询、表头与逐行校验、凭据读取、按 research D-007 的首次建库连接顺序执行建库建表/事务导入/提交前核对与统一错误映射（`contracts/client2-http-api.md`、research D-007/D-008），遵循 `data-model.md §3 识别结果`（FR-013–FR-019）
- [x] T029 [P] [US3] 在 `client2/static/app.js` 与 `client2/static/index.html` 接入“写入 MySQL”操作（仅识别成功后显示/启用）及状态（导入中/导入成功/失败）、凭据说明“使用 Windows 凭据管理器条目 `sql-opt-local-mysql`”、目标库表 `qr_transfer.orders` 展示，以及数据库/表/导入行数/核对结果展示（需求文档 §9.4、`contracts/client2-http-api.md`）（FR-014、FR-018、FR-019；SC-004、SC-005）
- [x] T030 [US3] 运行 `tests/test_mysql_import.py`（隔离测试库且仅清理该测试库，规则见 research D-010）与 `tests/test_client2_api.py`，验证首次建库、重复导入幂等、校验失败不写库且不执行数据库操作、凭据缺失/异常映射、回滚及建库建表副作用边界；按 quickstart.md 步骤 5–6 完成页面写入、核对与异常/安全抽查，并将证据与耗时记入 `docs/验收记录.md`（FR-014–FR-018；SC-003、SC-004、SC-005）

**检查点**：三个用户故事均可独立运行，完整传输到数据库流程可用。

---

## 阶段 6：收尾与全局事项

**目的**：完善文档、安全审计与最终端到端验收证据

- [x] T031 按需求文档 §12 与 plan.md 编写 `README.md`：概览与范围、环境与依赖安装、客户端 1 源码/打包命令、客户端 2 启动与页面使用、MySQL 凭据/库表、协议摘要、测试/构建命令、已知限制、授权与数据边界、依赖版本与许可证（FR-020、FR-021；SC-007）
- [x] T032 审计版本库内全部交付文件（源码、脚本、测试、文档、配置、忽略文件）及生成的日志/响应，检查数据库密码或凭据泄露、空异常捕获、非中文提示、外网调用与越界路径；修复问题并将结果记入 `docs/验收记录.md`（FR-019、FR-020；SC-006）
- [x] T033 按 quickstart.md 步骤 1–7 执行最终验收（含完整 `pytest -q`、`dist/客户端1/客户端1.exe` 构建/冒烟与无 Python 机器复核说明），核对性能目标并确认自动化测试仅使用隔离测试库、遵守安全护栏且未污染 `qr_transfer` 演示库；在 `docs/验收记录.md` 完成“需求 ID → 测试/证据 → 实际结果”映射、已知限制与未完成项（FR-021；SC-001–SC-008）

---

## 依赖与执行顺序

### 阶段依赖

- **阶段 1（环境搭建）**：无前置依赖，可立即开始。
- **阶段 2（基础核心）**：依赖阶段 1 完成，阻塞所有用户故事。
- **阶段 3–5（用户故事）**：均依赖阶段 2 完成；按优先级 US1 → US2 → US3 推进，标记 `[P]` 的模块可并行准备。
- **阶段 6（收尾）**：依赖所有目标用户故事完成。

### 用户故事依赖

- **US1（P1）**：阶段 2 完成后开始，不依赖其他故事，交付离线导出最小可用版本。
- **US2（P2）**：阶段 2 完成后开始；客户端 2 服务端与页面实现不依赖 US1 界面，但二维码往返测试（T016）使用 US1 的 `qrtrans/qrcode_gen.py` 与样例数据，人工验收上传 US1 导出的图片文件夹，因此按 US1 → US2 顺序推进。
- **US3（P3）**：依赖 US2 的结果标识接口与缓存，复用其结果数据模型。

### 各故事内部顺序

- 先编写测试，确认失败后再实现。
- 先完成核心辅助模块，再接入界面或路由。
- 先完成核心实现，再进行集成与验收。
- 每个故事通过检查点后再推进下一优先级。

### 并行机会

- 环境搭建：T004 可与 T001–T003 并行；T003 依赖 T002，T005 依赖 T001、T003。
- 基础核心：T008 可与 T006/T007 并行；T009 依赖 T006–T008。
- US1：T010 完成后，T011–T013 可并行；T014 依赖 T011–T013。
- US2：T016/T017 可并行；T018–T020 可并行；T021 依赖 T018、T019。
- US3：T023/T024 可并行；T025/T026 可并行；T027 依赖 T026，T028 依赖 T025–T027；T029 仅改静态文件，可与 T028 并行。
- 收尾：T031 → T032 → T033 顺序执行（T032 审计全部交付文件，T033 最后验收）。

## 并行示例：用户故事 1

```text
# T010 测试编写后，并行实现独立模块：
任务："T011 [P] [US1] 在 qrtrans/excel_io.py 实现工作簿读取与校验"
任务："T012 [P] [US1] 在 qrtrans/qrcode_gen.py 实现二维码生成与导出辅助"
任务："T013 [P] [US1] 创建 packaging/client1_entry.py 与 scripts/build_client1.ps1"
```

## 并行示例：用户故事 2

```text
# 并行编写两个测试套件：
任务："T016 [P] [US2] 在 tests/test_qr_roundtrip.py 编写二维码往返测试"
任务："T017 [P] [US2] 在 tests/test_client2_api.py 编写客户端 2 API 契约测试"

# 并行实现独立模块：
任务："T018 [P] [US2] 在 qrtrans/qrcode_decode.py 实现二维码识别封装"
任务："T019 [P] [US2] 在 client2/main.py 实现 FastAPI 应用骨架与结果缓存"
任务："T020 [P] [US2] 在 client2/static/ 构建原生中文页面"
```

## 并行示例：用户故事 3

```text
# 并行编写测试：
任务："T023 [P] [US3] 在 tests/test_mysql_import.py 编写真实 MySQL 集成测试"
任务："T024 [P] [US3] 扩展 tests/test_client2_api.py 的导入接口测试"

# 并行实现独立模块：
任务："T025 [P] [US3] 在 qrtrans/credentials.py 实现凭据读取封装"
任务："T026 [P] [US3] 在 qrtrans/mysql_import.py 实现表头映射与逐行校验"
```

## 实现策略

### 最小可用版本优先（仅 US1）

1. 完成阶段 1 环境搭建与阶段 2 基础核心。
2. 完成阶段 3 用户故事 1：离线读取样例、显示/导出二维码帧并打包独立 exe。
3. 通过 T015 验证后停下；此时可移交二维码文件夹，作为最小课堂交付。

### 增量交付

1. US1 检查点：离线导出二维码文件夹可用。
2. US2 检查点：上传、重组、校验流程不依赖数据库即可运行。
3. US3 检查点：完整写入本机 MySQL，具备核对与幂等能力。
4. 收尾：README、安全审计与完整验收证据就绪。

## 备注

- `[P]` 任务涉及不同文件且无未完成依赖。
- `[Story]` 标签仅用于用户故事阶段；环境搭建、基础核心与收尾任务不带故事标签。
- 按 spec.md 的 FR-021 与需求文档 §11 保留测试；真实 MySQL 集成测试仅在凭据/MySQL 临时不可用时允许显式跳过并打印原因，交付前必须在当前机器实际通过。
- 变更范围限定在 `qrtrans/`、`client1/`、`client2/`、`scripts/`、`packaging/`、`tests/`、`docs/`、`README.md` 与依赖文件，不修改无关文件。
- 代码、日志、响应、文档与提交中不得出现密码或敏感数据。
