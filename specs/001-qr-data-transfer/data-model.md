# Data Model: 二维码传数据

本文件定义实现所需的实体、字段约束、状态与关系；协议字节布局、QR 参数、目标表 DDL、错误码及 HTTP 映射以需求文档 §7、§9.1、§7.5 与 `contracts/client2-http-api.md` 为准，不在此重复。

## 实体关系

```text
订单工作簿 (1) ──编码分片──> 数据帧/二维码图片 (N) ──上传识别重组──> 识别结果 (1)
识别结果 (1) ──用户触发覆盖导入──> 订单记录 (N，存于本机 MySQL)
数据库凭据 (1) ──运行时提供用户名/密码──> 订单记录写入连接
```

## 1. 订单工作簿与 TransferPayload

| 字段 / 约束 | 说明 | 来源 |
| --- | --- | --- |
| `schema` | 固定 `"qr-transfer/v1"` | 需求文档 §7.1 |
| `sheet_name` | 第一个工作表的名称（样例为 `订单数据`） | 需求文档 §6、§7.1 |
| `headers` | 字符串数组；读取 Excel 时去除表头首尾空白并保存去除后的值，须非空、无重复；样例为订单编号、客户名称、产品名称、数量、金额 5 列 | 需求文档 §6、§7.1 |
| `rows` | 二维数组；跳过全空行，保持原顺序；每行长度等于 `len(headers)` | 需求文档 §7.1、§7.4 |
| 单元格类型 | `str`、`int`、`float`、`bool`、`None`；日期转 `YYYY-MM-DD`、日期时间转 `YYYY-MM-DDTHH:MM:SS`（依据单元格 `number_format` 区分纯日期/含时间格式）、时间转 `HH:MM:SS`；拒绝 `NaN`/`Infinity` | 需求文档 §7.1 |
| 样例规模 | 300 个数据行 × 5 列，固定随机种子 `20261215`，全虚构 | 需求文档 §6 |

`TransferPayload` 只包含上表的 JSON 负载字段（`schema`、`sheet_name`、`headers`、`rows`）；`checksum16` 是帧头与识别结果元数据，不属于 `TransferPayload`。加载、协议与导入阶段的校验规则分别见需求文档 §7.1、§7.4、§9.1（FR-002–FR-004、FR-015、FR-016）；失败时在对应阶段以中文错误提示拒绝。

实现补充：读取时跳过所有单元格为 `None` 或纯空白字符串的数据行；数据行超出表头列数且单元格非空判为 `INVALID_CELL_VALUE`；完全空白工作簿或无数据行判为 `EMPTY_WORKBOOK`，表头为空/重复/非文本判为 `INVALID_HEADERS`；损坏/不可读 `.xlsx` 判为 `INVALID_FILE`。协议帧解析要求 `index`/`total` 为无前导零十进制正整数、`checksum16` 为 16 位十六进制（比较统一小写）、`base64_chunk` 非空。

## 2. 数据帧与二维码图片

| 字段 | 约束 | 来源 |
| --- | --- | --- |
| 帧文本 | 由 `QRT1`、`index`、`total`、`checksum16`、`base64_chunk` 五段竖线分隔组成（精确格式见需求文档 §7.2） | 需求文档 §7.2 |
| `index` / `total` | 正整数，`1 <= index <= total`；同一批有效帧的 `total` 必须一致，不一致返回 `INVALID_FRAME` | 需求文档 §7.4、`contracts/client2-http-api.md` |
| `checksum16` | `sha256(json_bytes).hexdigest()[:16]`，16 位十六进制字符（编码端小写，比较统一按小写）；同一批有效帧必须一致，不一致返回 `MIXED_DATASET` | 需求文档 §7.2、§7.4 |
| `base64_chunk` | 每帧最多 300 个 Base64 字符（最后一帧可不足 300），非空且不含竖线字符，按 `index` 排序拼接后可 Base64 解码 | 需求文档 §7.2、§7.4 |
| 图片规格 | `ERROR_CORRECT_M`、`box_size = 8`、`border = 4`、RGB PNG | 需求文档 §7.3 |
| 导出约定 | 用户选择目录下唯一子目录 `qr_frames_<YYYYMMDD_HHMMSS>`（同秒冲突时追加 `_2`、`_3`…）；文件 `frame_0001.png` 起四位补零，共 `total` 张 | 需求文档 §8.1 A-F05、`contracts/artifact-handoff.md` |

帧头解析、重复帧去重、忽略警告与错误码/HTTP 状态见 `contracts/client2-http-api.md` 与需求文档 §7.4–§7.5；识别失败不产生识别结果。

## 3. 识别结果（内存缓存）

| 字段 | 说明 |
| --- | --- |
| `result_id` | `uuid4().hex`，缓存键；不存在、被淘汰或服务重启后失效 |
| 摘要统计 | `uploaded_files`、`valid_frames`、`total_frames`、`duplicate_frames`、`rows`、`columns`、`headers`、`sheet_name`、`checksum16`；字段定义以 `contracts/client2-http-api.md` 为准 |
| 数据模型 | 校验通过的 `TransferPayload`（`schema`、`sheet_name`、`headers`、`rows`）；`checksum16` 单独作为结果字段保存 |
| `ignored_files` | 警告忽略文件列表，元素含 `filename` 与中文 `reason`（供页面展示） |

**生命周期**：识别校验成功 → 写入内存 LRU 缓存（最多 8 条）→ 可供一次或多次导入；服务重启、进程退出或条目被淘汰后失效；失效后 `import-mysql` 返回 `RESULT_NOT_FOUND`。不生成 Excel，不提供文件下载。

## 4. 订单记录（MySQL）

目标库表默认 `qr_transfer.orders`，字符集 `utf8mb4`；库名与表名支持环境变量覆盖，须先通过合法标识符校验并使用反引号引用。精确 DDL 见需求文档 §9.1。

| 列 | 表头映射 | 类型 | 校验规则（FR-016） |
| --- | --- | --- | --- |
| `order_id` | 订单编号 | `VARCHAR(20)` 主键 | 非空字符串、长度 ≤20、数据内不重复 |
| `customer_name` | 客户名称 | `VARCHAR(100)` | 非空字符串、长度 ≤100 |
| `product_name` | 产品名称 | `VARCHAR(100)` | 非空字符串、长度 ≤100 |
| `quantity` | 数量 | `INT` | 非负整数，不接受布尔值 |
| `amount` | 金额 | `DECIMAL(12,2)` | 可解析为最多两位小数的非负数，使用 `Decimal` 处理 |

**导入约束**：仅当表头精确且仅包含上述 5 个字段时允许导入（列顺序不限、按表头名称映射）；表头与逐行校验先于读取凭据、连接数据库和建库建表，失败返回 `VALIDATION_ERROR` 且不执行任何数据库操作。导入处理顺序、事务覆盖、提交前核对、失败回滚与建库建表副作用以 `contracts/client2-http-api.md` 与需求文档 §9.1（FR-015–FR-018）为准。

## 5. 数据库凭据

- 来源：Windows 凭据管理器条目 `sql-opt-local-mysql`，运行时经 `keyring.get_credential` 获取用户名和密码。
- 约束：条目缺失、用户名或密码为空、`keyring` 调用异常均返回 `CREDENTIAL_NOT_FOUND` 且不泄露原始异常或凭据；不得硬编码、写入配置、日志、响应、前端或版本库；仅用于建立 MySQL 连接。
