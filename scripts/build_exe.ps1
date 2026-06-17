$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

& $python -m pip install --upgrade pyinstaller
& $python -m PyInstaller --noconfirm --onedir --windowed --name QwenRoleBot main.py

Write-Host "EXE output: dist\QwenRoleBot\QwenRoleBot.exe"

