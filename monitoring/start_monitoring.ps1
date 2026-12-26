# Start Prometheus and Grafana for RetailSight AI observability.
# Prefers Docker Compose if available; otherwise guides local binary startup.

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

if (Get-Command docker -ErrorAction SilentlyContinue) {
    Write-Host "Starting Prometheus (http://localhost:9090) and Grafana (http://localhost:3001) via Docker Compose..." -ForegroundColor Cyan
    Set-Location $ScriptDir
    docker compose up -d
    Write-Host "`nDone!" -ForegroundColor Green
    Write-Host "Prometheus: http://localhost:9090"
    Write-Host "Grafana:    http://localhost:3001  (admin / admin)"
    exit 0
}

$prom = Get-Command prometheus -ErrorAction SilentlyContinue
$graf = Get-Command grafana-server -ErrorAction SilentlyContinue

if ($prom -and $graf) {
    Write-Host "Starting local Prometheus and Grafana binaries..." -ForegroundColor Cyan
    $dataDir = Join-Path $ScriptDir "data\prometheus"
    New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
    Start-Process -FilePath $prom.Source -ArgumentList "--config.file=`"$ScriptDir\prometheus.yml`" --storage.tsdb.path=`"$dataDir`""
    Start-Process -FilePath $graf.Source
    Write-Host "`nStarted! Open:" -ForegroundColor Green
    Write-Host "Prometheus: http://localhost:9090"
    Write-Host "Grafana:    http://localhost:3000  (admin / admin)"
    exit 0
}

Write-Host "Neither Docker nor local Prometheus/Grafana binaries were found on PATH." -ForegroundColor Yellow
Write-Host ""
Write-Host "Install Option A (Recommended - Docker Desktop):" -ForegroundColor Cyan
Write-Host "  winget install Docker.DockerDesktop"
Write-Host "  Then run: cd `"$ScriptDir`" ; docker compose up -d"
Write-Host ""
Write-Host "Install Option B (Native Windows binaries):" -ForegroundColor Cyan
Write-Host "  Prometheus: https://prometheus.io/download/"
Write-Host "  Grafana:    https://grafana.com/grafana/download?platform=windows"
Write-Host "  Run Prometheus with: prometheus.exe --config.file=`"$ScriptDir\prometheus.yml`""
Write-Host "  Import dashboard: `"$ScriptDir\grafana\retailsight_dashboard.json`""
