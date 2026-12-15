param(
    [string]$Python = "D:\uv-data\environments\dataqrcode\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Error "未找到指定的 Python 解释器：$Python"
    exit 1
}

Write-Host "检查 Python 与 PyInstaller 是否可用..."
& $Python -c "import sys, PyInstaller; print('Python', sys.version.split()[0], 'PyInstaller', PyInstaller.__version__)"
if ($LASTEXITCODE -ne 0) {
    Write-Error "当前 Python 环境未安装可用的 PyInstaller，停止打包（不会切换环境）。"
    exit 1
}

$DistPath = Join-Path $ProjectRoot "dist"
$WorkPath = Join-Path $ProjectRoot "build\pyinstaller"
$SpecPath = Join-Path $ProjectRoot "build"
$Entry = Join-Path $ProjectRoot "packaging\client1_entry.py"

Write-Host "开始使用 PyInstaller 打包客户端1..."
& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "客户端1" `
    --distpath $DistPath `
    --workpath $WorkPath `
    --specpath $SpecPath `
    --paths $ProjectRoot `
    $Entry
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller 打包失败，请查看上方输出（不会切换 Python 环境）。"
    exit 1
}

$ExePath = Join-Path $DistPath "客户端1\客户端1.exe"
if (-not (Test-Path -LiteralPath $ExePath)) {
    Write-Error "未生成预期产物：$ExePath"
    exit 1
}

Write-Host "打包完成：$ExePath"
