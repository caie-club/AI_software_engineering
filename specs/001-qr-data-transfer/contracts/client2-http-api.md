# 客户端 2 HTTP API 契约

- 基地址：默认 `http://127.0.0.1:8000`，仅绑定回环地址；端口可配置。
- 错误统一结构（所有失败响应，含框架级错误）：

```json
{
  "error": {
    "code": "MISSING_FRAMES",
    "message": "缺少二维码帧，请补导出缺失帧后重试。",
    "details": { "missing": [2, 3] }
  }
}
```

- 错误对象固定为 `{"error": {"code", "message", "details"}}`；`message` 为中文；禁止返回堆栈、密码或敏感路径。
- `details` 恒为 JSON 对象：无附加字段时为 `{}`，不得省略、为 `null` 或数组；仅 `MISSING_FRAMES` 与 `VALIDATION_ERROR` 携带附加字段（见下表）。
- 框架级错误同样使用统一结构：`/api/decode` 的请求解析或字段校验失败（如缺少 `files` 字段）映射为 `INVALID_FILE`（400）；未匹配路由、方法不允许及其他未捕获异常映射为 `INTERNAL_ERROR`（分别对应 HTTP 404/405/500），`details` 为 `{}`，message 为中文且不泄露内部信息。
- `EMPTY_WORKBOOK`、`INVALID_HEADERS`、`INVALID_CELL_VALUE` 仅用于客户端 1 的 Excel 读取内部错误（以中文弹窗/状态提示展示），不作为客户端 2 HTTP 响应返回。

## HTTP 状态映射

| 错误码 | HTTP | `details` | 触发场景（FR） |
| --- | --- | --- | --- |
| `INVALID_FILE` | 400 | `{}` | 空上传、文件类型不支持、空文件、无法读取或损坏、超过单文件大小/文件数量/总大小限制，以及 `/api/decode` 请求解析失败或缺少 `files` 字段（FR-003、FR-011） |
| `NO_QR_FOUND` | 422 | `{}` | 可读取的上传图片中没有任何以 `QRT1` 后跟竖线字符开头的协议帧（FR-003） |
| `INVALID_FRAME` | 422 | `{}` | 以 `QRT1` 后跟竖线字符开头的帧帧头格式/字段不合法；含同一批帧 `total` 不一致、同 `index` 帧内容冲突、`checksum16` 非 16 位十六进制或空 `base64_chunk`（FR-003） |
| `MIXED_DATASET` | 422 | `{}` | 混入不同数据集（同一批帧 `checksum16` 不一致）的帧（FR-003） |
| `MISSING_FRAMES` | 422 | `{"missing": [int, ...]}` | 缺少帧；数组为升序缺失序号（FR-003） |
| `INVALID_BASE64` / `DECOMPRESS_FAILED` | 422 | `{}` | 负载 Base64 解码失败 / zlib 解压失败（FR-003） |
| `CHECKSUM_MISMATCH` | 422 | `{}` | 解压后整包校验不一致（FR-003） |
| `INVALID_JSON` | 422 | `{}` | UTF-8 解码或 JSON 解析失败（FR-003） |
| `UNSUPPORTED_SCHEMA` / `INVALID_PAYLOAD` | 422 | `{}` | schema 不支持 / 数据结构校验失败（FR-003） |
| `RESULT_NOT_FOUND` | 404 | `{}` | 结果标识不存在、已被淘汰或服务重启（FR-013） |
| `VALIDATION_ERROR` | 422 | `{"row": int 或 null, "field": string 或 null, "reason": string}` | 导入前表头或逐行数据校验失败；`row` 为数据行号（从 1 开始，不含表头；表头错误为 `null`），`field` 为表头或字段名（未知为 `null`），`reason` 为中文原因（FR-015、FR-016） |
| `CREDENTIAL_NOT_FOUND` | 500 | `{}` | `keyring` 条目缺失、用户名/密码为空或读取异常（FR-014、FR-018） |
| `DB_CONNECTION_FAILED` | 503 | `{}` | 连接本机 MySQL 失败（FR-018） |
| `DB_IMPORT_FAILED` | 500 | `{}` | 建库建表、写入或核对失败（含目标表结构不兼容）；写入/核对失败已回滚，建库建表副作用见下方处理顺序（FR-017、FR-018） |
| `INTERNAL_ERROR` | 500（框架级未匹配路由/方法不允许分别为 404/405） | `{}` | 其他未预期错误；框架级路由/方法错误使用对应 HTTP 状态（FR-019） |

## 帧解析补充规则

- 帧头以 `|` 分隔必须正好 5 段：`QRT1`、`index`、`total`、`checksum16`、`base64_chunk`；`index`、`total` 为正整数且 `1 <= index <= total`，`checksum16` 为 16 位十六进制字符（比较统一按小写），`base64_chunk` 非空；不满足按 `INVALID_FRAME` 处理。
- 同一批有效帧的 `total` 必须一致，不一致返回 `INVALID_FRAME`；`checksum16` 不一致返回 `MIXED_DATASET`。
- 同一 `index` 且 `base64_chunk` 相同视为重复帧，计入 `duplicate_frames`，不算错误；同一 `index` 但 `base64_chunk` 不同视为冲突无效帧，返回 `INVALID_FRAME`。
- 识别文本不以 `QRT1|` 开头的图片按无关二维码记警告忽略；若所有可读取图片均无 `QRT1|` 开头文本则返回 `NO_QR_FOUND`。

## GET /

- 返回客户端 2 中文操作页面（HTML），本地静态资源，不引用 CDN；状态 200。

## GET /api/health

- 响应 200：`{"status": "ok"}`。

## POST /api/decode

- 请求：`multipart/form-data`，字段名 `files`，可重复的图片文件；支持 `.png`、`.jpg`、`.jpeg`、`.bmp`、`.webp`。
- 限制：单文件 ≤10MB、单次最多 200 个文件、总大小 ≤50MB（可配置常量）。
- 文件处理：空上传、类型不支持、空文件、无法读取或损坏、超限时整批拒绝并返回 `INVALID_FILE`（400）；可读取但无法识别二维码或识别文本不以 `QRT1|` 开头的单张图片记入 `ignored_files` 警告并忽略；无可识别的 `QRT1|` 帧返回 `NO_QR_FOUND`（422）；其余校验失败按上表返回对应错误码，不产生 `result_id`、不写数据库（FR-003、FR-011、FR-012）。
- 成功 200 响应字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `result_id` | string | 本次识别结果标识，用于后续写入数据库 |
| `uploaded_files` | int | 本次上传的文件总数（包含 `ignored_files` 中的文件） |
| `valid_frames` | int | 去重后的有效协议帧数（参与重组的唯一 `index` 数；成功时等于 `total_frames`） |
| `total_frames` | int | 协议帧头中的总帧数 |
| `duplicate_frames` | int | 重复出现的有效帧次数（有效协议帧文件数 − `valid_frames`，不算错误） |
| `ignored_files` | array | 警告忽略的文件，每项含 `filename` 与中文 `reason`（忽略/警告原因，供页面展示）；不计入 `valid_frames` 或 `duplicate_frames` |
| `rows` | int | 数据行数（样例为 300） |
| `columns` | int | 列数（样例为 5） |
| `headers` | array[string] | 表头 |
| `sheet_name` | string | 工作表名 |
| `checksum16` | string | 整包校验值前 16 位十六进制 |

- 示例：上传 11 张有效帧图片 + 1 张重复帧图片时，`uploaded_files=12`、`valid_frames=11`、`total_frames=11`、`duplicate_frames=1`。
- 失败：统一错误结构；识别失败不产生 `result_id`，不写数据库。
- 结果缓存：结果仅保存在服务内存 LRU 缓存中，最多 8 条；条目被淘汰、不存在或服务重启后 `import-mysql` 返回 `RESULT_NOT_FOUND`（FR-013）。

## POST /api/results/{result_id}/import-mysql

- 请求：路径参数 `result_id`；可选空 JSON 体。
- 成功 200 响应字段（数值示例见需求文档 §9.2）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `database` | string | 实际导入的数据库名 |
| `table` | string | 实际导入的表名 |
| `imported_rows` | int | 导入行数（样例为 300） |
| `verified_rows` | int | 核对得到的行数 |
| `sum_quantity` | number | 核对的数量合计 |
| `sum_amount` | number | 核对的金额合计 |
| `verified` | boolean | 核对是否通过 |

- 处理顺序：查找结果标识 → 表头与逐行校验 → 读取凭据 → 不指定默认数据库连接 MySQL（连接参数按需求文档 §9.1 默认值并支持环境变量覆盖，库名/表名校验合法标识符并使用反引号引用）→ 执行 `CREATE DATABASE IF NOT EXISTS` 并切换/使用目标库 → 执行 `CREATE TABLE IF NOT EXISTS` → 事务内清空目标表（`DELETE`）、参数化批量插入并在提交前核对行数与 `SUM(quantity)`、`SUM(amount)` → 提交或回滚。
- 校验与失败：结果不存在或校验失败时不读取凭据、不连接数据库、不执行建库建表或写入；表头/行校验失败返回 `VALIDATION_ERROR` 并带 `details`；凭据/数据库错误按上表状态码返回。建库建表在事务前执行且不随事务回滚；建库建表成功但后续失败时，本次新建且无数据的空库/空表可保留，已存在库表及其原有数据保持完整，不自动删库或删表（FR-013–FR-019）。
- 幂等：同一 `result_id` 多次调用保持目标表 300 行且核对通过（FR-017、SC-004）。
