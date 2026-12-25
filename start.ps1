$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw '请先在项目目录创建 .venv 并安装 backend/requirements.txt。'
}
if (-not (Test-Path -LiteralPath '.\frontend\dist\index.html')) {
    throw '请先执行 npm run build --prefix frontend。'
}
Write-Host '个人知识库 http://127.0.0.1:8000'
& $python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
