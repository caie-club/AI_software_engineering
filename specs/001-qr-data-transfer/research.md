# Research: 二维码传数据

本文件只记录实现层决策与备选方案；需求已固定的协议字段、表结构、错误码和命令以 `二维码传数据项目需求文档.md` 及 `contracts/` 为准。

## D-001 运行环境与依赖

- **Decision**: 全部 Python 命令使用 `D:\uv-data\environments\dataqrcode\Scripts\python.exe`；运行时依赖与开发依赖按需求文档 §4 列表安装最新稳定版，并把实际安装版本写入 `requirements.txt` / `requirements-dev.txt`，记录许可证核查结果；不使用 `mysql-connector-python`。若按需求文档 §4 改用 `opencv-python-headless`，同步更新依赖文件、README、许可证记录与验收记录。
- **Rationale**: 环境与依赖可复现，满足 constitution I；`PyMySQL + cryptography` 为纯 Python 方案，便于打包并兼容 MySQL 8 的 `caching_sha2_password`。
- **Alternatives considered**: 系统全局 Python 或其他虚拟环境（规则禁止）；`mysql-connector-python`（需求文档明确不用）。

## D-002 核心模块与统一错误模型

- **Decision**: 业务逻辑集中在纯 Python 包 `qrtrans`，不依赖 UI 或 Web 框架；内部使用统一异常类型携带 `code`、中文 `message`、`details`（`details` 恒为对象，默认 `{}`），由客户端 2 的错误处理器映射为 HTTP 状态与统一 JSON，由客户端 1 映射为中文弹窗/状态提示。
- **Rationale**: 满足 FR-019、FR-021 与 constitution IV；错误码集中管理，避免各层重复判断与泄露内部信息。
- **Alternatives considered**: 把业务逻辑写进界面/路由（不可独立测试、重复）；各处零散抛异常字符串（错误码不一致）。

## D-003 协议编解码

- **Decision**: 严格实现需求文档 §7.2–§7.4 与 `contracts/client2-http-api.md`：固定 JSON 序列化参数、SHA-256 前 16 位（16 位十六进制，比较统一小写）、zlib level 9、Base64、最多 300 字符分片（末帧可不足）与 `QRT1` 帧格式；解析时校验字段数、范围、同批次 `total`（不一致返回 `INVALID_FRAME`）/`checksum16`（不一致返回 `MIXED_DATASET`）、去重排序、同 `index` 不同片段冲突（`INVALID_FRAME`）、缺帧列表及 Base64/zlib/JSON/schema 错误。若实现需要调整任何协议参数，必须先同步更新需求文档（需求文档 §7.3）。
- **Rationale**: 两端互操作与自动化测试依赖确定性的字节级规则；补充规则消除歧义并保持协议自洽。
- **Alternatives considered**: 自定义简化协议或更换压缩/编码方式（偏离已确认需求，禁止）。

## D-004 二维码生成与识别

- **Decision**: 使用 `qrcode` 以需求文档 §7.3 参数生成二维码，使用 `zxing-cpp` 识别；界面显示使用最近邻缩放。实施后必须实测样例生成的全部 PNG 均可被客户端 2 100% 识别（测试与验收记录留证）；若识别失败，先按需求文档 §7.2–§7.3 调整 `CHUNK_SIZE` 或渲染参数并同步更新需求文档。仅当 `zxing-cpp` 安装或识别失败时按需求文档 §4 评估 `opencv-python-headless`，且全部测试仍须通过、依赖/许可证/README/验收记录同步更新。
- **Rationale**: 满足 FR-002、FR-003、SC-002；避免实际生成的二维码不可识别。
- **Alternatives considered**: 使用其它二维码库（需求文档未列、增加依赖）；模糊插值显示（降低识别率，禁止）。

## D-005 Excel 读取与样例生成

- **Decision**: `openpyxl.load_workbook(..., data_only=True)` 只读第一个工作表的值语义：读取时去除表头首尾空白并保存去除后的表头值，校验非空且唯一；跳过全空数据行，允许字符串/整数/浮点数/布尔/空值，日期转为 ISO 日期字符串、日期时间转为 ISO 日期时间字符串，出现 `NaN`/`Infinity` 报非法值。样例由固定种子 `20261215` 生成并输出 `data/订单数据_300行.xlsx`（工作表 `订单数据`）。测试比较逻辑数据与协议级哈希，不比较 xlsx 压缩包字节哈希。
- **Rationale**: 符合需求文档 §6、§7.1 与 FR-001、FR-004；保证确定性与跨环境可重复。
- **Alternatives considered**: 引入 `pandas`（额外依赖且超出范围）；比较 xlsx 字节哈希（受时间戳/版本影响，需求文档禁止）。

## D-006 客户端 2 内存结果缓存与同步边界

- **Decision**: 在 `app.state` 中维护带锁的 `OrderedDict` 结果缓存，按 LRU 保留最近 8 条结果，以 `uuid4().hex` 作为 `result_id`；仅保存校验通过的摘要与数据模型，进程重启即清空；不存在或被淘汰的标识返回 404/`RESULT_NOT_FOUND`；调用同步 PyMySQL 的路由使用同步 `def`（由 FastAPI 线程池执行）或显式线程池，避免阻塞事件循环。
- **Rationale**: 满足 FR-013、FR-019 与需求文档 §9.2；单用户课堂场景无需持久化队列。
- **Alternatives considered**: 写入磁盘/SQLite/外部缓存或任务队列（超出范围）；无限字典缓存（内存无界）；异步路由中直接阻塞数据库调用（阻塞事件循环）。

## D-007 MySQL 连接、事务导入与核对

- **Decision**: 表头与逐行校验先于读取凭据、连接数据库与建库建表，校验失败不触发任何数据库操作。连接参数按需求文档 §9.1 默认值并支持环境变量覆盖，`charset="utf8mb4"`；库名/表名须校验为合法标识符并使用反引号引用。**首次建库必须先不指定默认数据库连接**，执行 `CREATE DATABASE IF NOT EXISTS` 并切换/使用目标库（`select_db`/`USE`），再执行 `CREATE TABLE IF NOT EXISTS`；建库建表在事务前执行、不随事务回滚。导入事务内完成“清空目标表 → 参数化批量插入 → 提交前核对行数与 `SUM(quantity)`、`SUM(amount)` → 提交”，任一步失败回滚；建库建表成功但后续失败时允许保留本次新建且无数据的空库/空表，已存在库表及其数据保持不变，不自动删库或删表；已有表结构不兼容时捕获数据库异常返回 `DB_IMPORT_FAILED`。
- **Rationale**: 保证 FR-017、FR-018 的事务原子性与幂等覆盖；不指定默认库连接解决首次建库时 `Unknown database` 失败问题；把核对放在提交前，才能满足“核对失败已回滚”。
- **Alternatives considered**: 带不存在的默认库名连接（首次建库失败）；提交后再核对（失败无法回滚，违背需求文档 §7.5）；逐行 upsert（不符合整表覆盖语义）；自动删表重建（禁止）。

## D-008 凭据读取与错误映射

- **Decision**: 凭据仅通过 `keyring.get_credential("sql-opt-local-mysql", None)` 在运行时读取；条目缺失、用户名/密码为空或 `keyring` 调用异常均映射为 `CREDENTIAL_NOT_FOUND` 且不泄露原始异常；连接失败为 `DB_CONNECTION_FAILED`；建库建表、写入或核对失败为 `DB_IMPORT_FAILED`；不记录、不返回密码或堆栈。统一错误结构、状态码与 `details` 字段按 `contracts/client2-http-api.md`（含框架级错误处理）。
- **Rationale**: 满足 FR-014、FR-018、FR-020 与 constitution II；测试可 mock `keyring` 覆盖缺失、异常与空值分支。
- **Alternatives considered**: 环境变量/明文配置/页面输入数据库密码（需求文档禁止）；原样抛出数据库异常（泄露敏感信息）。

## D-009 客户端 1 界面、导出与打包

- **Decision**: Tkinter 界面按需求文档 §8.2 最小布局与中文提示实现；播放使用 `after(800ms)` 定时切换并在末帧后回到第一帧，未加载 Excel 前禁用播放/切换/导出；导出在用户选择目录下创建唯一 `qr_frames_%Y%m%d_%H%M%S` 子目录（同秒冲突时依次追加 `_2`、`_3`…），按四位补零序号写 `frame_0001.png` 等。使用 PyInstaller `--onedir --windowed`、入口 `packaging/client1_entry.py`、名称 `客户端1`；实施前验证 PyInstaller 对 Python 3.14.10 的支持，若不支持则停止并请用户确认，不切换环境。
- **Rationale**: 满足 FR-006–FR-009 与需求文档 A-F11；不越出用户选择目录写入；打包结果符合 `dist/客户端1/客户端1.exe` 约定。
- **Alternatives considered**: 使用 `--onefile`、把依赖打进单文件（需求文档约定目录版）；未确认兼容性就切换 Python 环境（constitution III 禁止）。

## D-010 测试与验收策略

- **Decision**: 按需求文档 §11 落地 pytest：协议单元测试、Excel 读取测试、二维码往返测试、客户端 2 API 测试、真实 MySQL 集成测试；GUI 仅做必要手工冒烟与 packaging 产物启动检查；验收结果写入 `docs/验收记录.md` 与 `README.md`。集成测试使用独立测试库，由环境变量 `QR_MYSQL_TEST_DATABASE` 指定（默认 `qr_transfer_test`），名称须匹配 `^[A-Za-z0-9_]+_test$` 且不得为课堂演示库 `qr_transfer` 或其他非测试库，否则显式跳过并打印原因，不执行任何清理；仅清理该测试库中测试创建的表/对象（若测试库由测试新建，测试结束可删除该测试库），测试结束按 `finally`/fixture 清理，绝不触碰其他数据库。凭据/MySQL 暂不可用时集成测试可显式 skip 并打印原因，但交付前必须在当前机器实际跑通并记录。
- **Rationale**: 满足 FR-021、SC-001–SC-008 与 constitution IV；避免测试污染课堂演示库或其他业务库。
- **Alternatives considered**: 仅使用 mock 而不跑真实 MySQL（无法验证凭据与 MySQL 8 认证兼容）；在演示库或非 `_test` 库上测试或清理（破坏数据，禁止）。

## 实现补充细节（2026-12-15，已与实现及测试同步）

- **协议帧解析**：`index`/`total` 按正则 `^[1-9][0-9]*$` 校验（正整数、无前导零），`checksum16` 接受 16 位十六进制字符并统一转小写比较，`base64_chunk` 必须非空；解析阶段先全部检查帧头格式，再检查同一批 `total` 一致（`INVALID_FRAME`）、`checksum16` 一致（`MIXED_DATASET`）、同 `index` 片段冲突（`INVALID_FRAME`），之后才做缺帧检测与负载解码。错误消息固定为中文，集中在 `qrtrans/protocol.py` 的 `ERROR_MESSAGES`。
- **Excel 读取细节**：记录每个单元格的 `number_format` 以区分纯日期与日期时间——零点且格式不含 `h`/`s` 时输出 `YYYY-MM-DD`，否则输出 `YYYY-MM-DDTHH:MM:SS`；时间输出 `HH:MM:SS`。表头行仅去除末尾空单元格，表头逐列去首尾空白并校验非空文本、无重复；数据行超过表头列数的非空单元格判为 `INVALID_CELL_VALUE`；完全空白行跳过；完全空工作簿/无数据行判为 `EMPTY_WORKBOOK`。
- **导出目录**：同秒目录重名时按 `_2`、`_3`… 递增；导出失败抛出带中文消息的 `QrTransferError`（客户端 1 以弹窗/状态提示展示）。
- **上传与识别**：`POST /api/decode` 先校验文件数量（≤200）、扩展名白名单、单文件大小（≤10MB）与累计总大小（≤50MB）、非空和 PIL 可读取；类型不支持/空/损坏/超限整批返回 `INVALID_FILE`。可读取但无二维码或识别文本不以 `QRT1|` 开头的图片记入 `ignored_files`（含 `filename` 与中文 `reason`）；无任何 `QRT1|` 文本返回 `NO_QR_FOUND`。同步路由读取 `UploadFile.file` 并以普通 `def` 声明，由 FastAPI 线程池执行。
- **MySQL 导入**：`get_mysql_config()` 每次调用读取 `QR_MYSQL_*` 环境变量；库名/表名须匹配 `^[A-Za-z0-9_]{1,64}$` 后再以反引号引用，非法配置返回 `DB_IMPORT_FAILED` 且不读取凭据。`import_payload` 顺序为：表头与逐行校验 → 配置与标识符校验 → 读取 keyring 凭据 → 不指定默认库连接 → 建库/切换/建表并提交 → 事务内 `DELETE` + 参数化 `executemany` + 提交前核对行数与 `SUM(quantity)`、`SUM(amount)` → 提交或回滚。核对函数 `_verify_imported` 可注入故障用于回滚测试。
- **凭据读取**：`qrtrans/credentials.py` 仅调用 `keyring.get_credential("sql-opt-local-mysql", None)`；条目缺失、用户名/密码为空或调用异常均以 `CREDENTIAL_NOT_FOUND` 对外呈现。
- **测试库隔离**：`tests/conftest.py` 的 `mysql_test_db_name` 护栏要求 `QR_MYSQL_TEST_DATABASE`（默认 `qr_transfer_test`）匹配 `^[A-Za-z0-9_]+_test$` 且非 `qr_transfer`，否则显式 skip 且不清理；`tests/test_mysql_import.py` 的 `mysql_env` 在每个测试前后仅删除该隔离测试库，连接失败/凭据不可用时打印原因显式 skip，绝不触碰演示库或其他业务库。
