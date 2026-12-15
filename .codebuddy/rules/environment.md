---
alwaysApply: true
enabled: true
---

# 环境与命令规则

## Python 环境
- 本项目所有 Python 代码、脚本、依赖安装和测试，一律使用 uv 虚拟环境 `D:\uv-data\environments\dataqrcode`。
- 运行 Python 时使用该环境的解释器：`D:\uv-data\environments\dataqrcode\Scripts\python.exe`。
- 不要使用系统全局 Python 或其他虚拟环境；开发中需要的任何第三方库都可以直接安装到这个虚拟环境里。
- 安装库时默认使用当前最新的稳定版，并把实际安装的版本记录到项目的依赖文件中。

## Shell
- 执行命令时使用新版 PowerShell（`pwsh`），不要使用自带的 Windows PowerShell 5.1 或 bash。
- 每次按当前环境动态获取 `pwsh`（如 `Get-Command pwsh`），不写死路径和版本号。
- 若当前会话不是新版 PowerShell（可检查 `$PSVersionTable.PSEdition` 是否为 `Core`），改用 `pwsh -NoProfile -Command '...'` 执行命令。
