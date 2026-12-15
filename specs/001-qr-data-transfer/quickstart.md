# Quickstart: 二维码传数据

本文件是端到端验证指南，不包含实现代码；命令、路径与规则以 `二维码传数据项目需求文档.md` §4、§12 为准，操作细节与验收标准见需求文档 §11.2。若实际入口实现与文档存在等价差异，以 `README.md` 和实际命令为准并记录。

## 前置条件

- Windows 11 x64，项目根目录 `D:\Python\LangChain\二维码传数据项目`。
- 已安装 Python 环境：`D:\uv-data\environments\dataqrcode\Scripts\python.exe`（Python 3.14.10）。
- 本机 MySQL 8.2.0 服务 `MySQL82` 运行，监听 `127.0.0.1:3306`；Windows 凭据管理器存在条目 `sql-opt-local-mysql`，且可登录本机演示库（密码不可写入命令、日志或文档）。
- 无 Python 的 Windows 11 机器上的 exe 复核由教师/用户课前完成并记录。

## 步骤

### 1. 安装依赖并生成样例数据

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" -m pip install -r requirements-dev.txt
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" scripts\generate_sample_data.py
```

预期：生成 `data\订单数据_300行.xlsx`（工作表 `订单数据`，300 个数据行 × 5 列，重复生成逻辑一致）。

### 2. 运行自动化测试

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" -m pytest -q
```

预期：协议、Excel、二维码往返、客户端 2 API 与真实 MySQL 集成测试全部通过；集成测试使用 `QR_MYSQL_TEST_DATABASE`（默认 `qr_transfer_test`，须 `_test` 结尾）并仅清理该测试库中测试创建的对象（测试库由测试新建时可删除该测试库），不影响 `qr_transfer` 演示库或其他业务库；输出记录到验收文档。

### 3. 客户端 1：源码运行、加载样例并导出

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" -m client1.app
```

操作与预期（完整交互见需求文档 §8、§11.2）：

1. 选择 `data\订单数据_300行.xlsx`，界面显示文件名、工作表名、300 行、5 列、表头及总帧数 N；未加载前播放、切换、导出不可用。
2. 验证“第一帧”“上一帧”“播放/暂停”“下一帧”、显示“第 x / N 帧”、约 800ms 切换及末帧循环回第一帧。
3. 导出到所选基础目录，预期生成唯一 `qr_frames_<YYYYMMDD_HHMMSS>` 子目录（冲突时追加 `_2` 等），内含 N 张 `frame_0001.png` 等图片，界面显示路径与数量。
4. 用空工作簿/非法文件验证中文错误提示且不崩溃，并可重新选择文件。

### 4. 客户端 2：启动、上传与识别

```powershell
& "D:\uv-data\environments\dataqrcode\Scripts\python.exe" -m uvicorn client2.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/`：

1. 确认页面可访问且仅本机回环监听；`GET /api/health` 返回 `{"status":"ok"}`。
2. 选择步骤 3 导出的整个二维码图片文件夹，页面显示已选文件数；点击“开始识别”。
3. 预期显示上传文件数、有效帧数/总帧数、去重数量、行数 300、列数 5、表头与 `result_id`，无警告文件；页面无 Excel 下载入口。
4. 验证变体：图片乱序或重复上传仍成功重组；删除一张图片后上传显示缺失帧序号且不产生 `result_id`。

### 5. 客户端 2：写入本机数据库并核对

1. 识别成功后确认页面显示凭据说明“使用 Windows 凭据管理器条目 `sql-opt-local-mysql`”及目标库表 `qr_transfer.orders`，点击“写入 MySQL”，预期显示数据库名、表名、导入行数 300、核对通过。
2. 通过本机 MySQL 客户端以交互方式查询 `qr_transfer.orders`（密码从凭据管理器获取，不写入命令或文档），核对 300 行、中文内容、数量与金额与源表一致。
3. 对同一结果再次点击“写入 MySQL”，预期目标表仍为 300 行；使用伪造 `result_id` 调用应返回 404/`RESULT_NOT_FOUND`。

### 6. 异常与安全抽查

- 按需求文档 §11.2 抽查空上传、类型不支持、空文件、无法读取/损坏、超限上传返回 `INVALID_FILE`；可读取但无法识别二维码或无关二维码记警告忽略，不阻断完整有效数据集。
- 缺帧、混入其他数据集可通过页面上传变体验证；表头不符、订单编号重复、金额/数量非法等（由自动化测试覆盖）均不写入数据库，导入校验失败不执行任何数据库操作。
- 写入或核对失败时事务回滚、原有数据保持不变；建库建表成功但后续失败时允许保留新建空库/空表且不自动删库表（故障注入由自动化测试覆盖）。
- 凭据条目缺失可临时重命名凭据或用 mock 验证，返回 `CREDENTIAL_NOT_FOUND`；停止 MySQL 服务后点击“写入 MySQL”，连接阶段失败返回 `DB_CONNECTION_FAILED`；导入过程中断（由自动化测试故障注入覆盖）则回滚并返回 `DB_IMPORT_FAILED`，均不泄露堆栈。
- 检查日志、响应与版本库变更，不出现数据库密码。

### 7. 客户端 1 打包冒烟

```powershell
pwsh -NoProfile -File scripts\build_client1.ps1
```

预期：生成 `dist\客户端1\客户端1.exe`；双击或在其目录执行 `.\客户端1.exe` 可打开窗口并完成步骤 3。若 PyInstaller 不支持 Python 3.14.10，按需求文档 A-F11 停止并请用户确认，不切换环境。无 Python 的 Windows 11 机器复核由教师/用户执行并记录结果。

## 验收记录

- 按 `docs/验收记录.md` 登记“需求 ID → 测试/证据 → 实际结果”，包含自动化测试输出摘要、真实 MySQL 集成测试、GUI/exe 冒烟与已知限制。
- 性能目标与实测耗时对照：读取编码 ≤10 秒、导出 ≤10 秒、识别重组 ≤15 秒、MySQL 导入 ≤5 秒（不含首次建库）。
