$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
docker compose stop
if ($LASTEXITCODE -ne 0) {
    Write-Host "Unable to stop the containers. Check that Docker Desktop is running." -ForegroundColor Red
    exit $LASTEXITCODE
}
Write-Host "AI PM Assistant stopped. Your data and Ollama models have been preserved." -ForegroundColor Green
