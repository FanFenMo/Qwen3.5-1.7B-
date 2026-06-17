$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$projectRoot = [System.IO.Path]::GetFullPath((Get-Location).Path)
$releaseRoot = [System.IO.Path]::GetFullPath((Join-Path $projectRoot "release\QwenRoleBot"))
if (-not $releaseRoot.StartsWith($projectRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to package outside project root: $releaseRoot"
}

if (Test-Path $releaseRoot) {
    Remove-Item -LiteralPath $releaseRoot -Recurse -Force
}

New-Item -ItemType Directory -Force -Path $releaseRoot | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $releaseRoot "models") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $releaseRoot "data") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $releaseRoot "data\notes") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $releaseRoot "logs") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $releaseRoot "outputs") | Out-Null

Copy-Item -Recurse -Force src,config,datasets,docs,scripts,assets,data_sources -Destination $releaseRoot
Copy-Item -Force main.py,start.bat,start_blackshore.bat,requirements.txt,README.md -Destination $releaseRoot

$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (Test-Path $python) {
    & $python (Join-Path $releaseRoot "scripts\init_release_db.py")
} else {
    Write-Warning "Python virtual environment not found, release database will be initialized on first start."
}

if (Test-Path "dist\QwenRoleBot") {
    Copy-Item -Recurse -Force "dist\QwenRoleBot" -Destination (Join-Path $releaseRoot "dist")
}

if (Test-Path "models\qwen3-1.7b") {
    Copy-Item -Recurse -Force "models\qwen3-1.7b" -Destination (Join-Path $releaseRoot "models\qwen3-1.7b")
}

if (Test-Path "outputs\shorekeeper_lora_adapter_qwen3_1_7b") {
    Copy-Item -Recurse -Force "outputs\shorekeeper_lora_adapter_qwen3_1_7b" -Destination (Join-Path $releaseRoot "outputs\shorekeeper_lora_adapter_qwen3_1_7b")
}

Get-ChildItem -LiteralPath $releaseRoot -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force

Write-Host "Release folder ready: $releaseRoot"
