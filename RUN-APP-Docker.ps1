$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Checking Docker Desktop..." -ForegroundColor Cyan
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Docker is not installed or not available in PATH. Install Docker Desktop, then reopen PowerShell." -ForegroundColor Red
    exit 1
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Desktop is not running. Open Docker Desktop, wait until it says Engine running, then retry." -ForegroundColor Red
    exit 1
}

if (-not $env:USERPROFILE) {
    Write-Host "Cannot determine the Windows user profile folder." -ForegroundColor Red
    exit 1
}

$env:OLLAMA_DATA_DIR = (Join-Path $env:USERPROFILE ".ollama").Replace("\", "/")
if (-not (Test-Path (Join-Path $env:USERPROFILE ".ollama\models"))) {
    Write-Host "Ollama model folder not found at $env:OLLAMA_DATA_DIR\models" -ForegroundColor Yellow
    Write-Host "The Ollama container may need to download the selected model again." -ForegroundColor Yellow
}

Write-Host "Building and starting AI PM Assistant + Ollama..." -ForegroundColor Cyan
docker compose up --build -d
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Compose failed. Copy the complete error message and send it for diagnosis." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "App started. Opening http://localhost:8501" -ForegroundColor Green
Start-Process "http://localhost:8501"
