<#
.SYNOPSIS
  One-command demo: starts the live platform, the API (:8000) and the web UI (:5173) through scripts\dev.ps1, waits until
  they answer, and prints the URLs and the next commands.
.EXAMPLE
  .\scripts\run_demo.ps1
  .\scripts\run_demo.ps1 -Inject schema_rename_column   # also injects a fault once the platform is up
  .\scripts\run_demo.ps1 -NoWeb                          # platform + API only
  .\scripts\stop.ps1                                     # stop everything
#>
param(
    [int]$Seed = 42,
    [int]$CycleSeconds = 15,
    [string]$Inject = "",
    [switch]$NoWeb,
    [int]$TimeoutSeconds = 90
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py) -or (-not $NoWeb -and -not (Test-Path (Join-Path $root "web\node_modules")))) {
    Write-Host "Environment not ready; running scripts\setup.ps1 first." -ForegroundColor Yellow
    if ($NoWeb) { & (Join-Path $PSScriptRoot "setup.ps1") -SkipWeb } else { & (Join-Path $PSScriptRoot "setup.ps1") }
    if ($LASTEXITCODE -ne 0) { throw "setup failed" }
}
if (Test-Path (Join-Path $root "runs\.dev_pids.json")) {
    Write-Host "A previous demo is still registered (runs\.dev_pids.json). Run .\scripts\stop.ps1 first." -ForegroundColor Yellow
    exit 1
}

$devArgs = @{ Seed = $Seed; CycleSeconds = $CycleSeconds }
if ($NoWeb) { $devArgs.NoWeb = $true }
& (Join-Path $PSScriptRoot "dev.ps1") @devArgs
if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw "dev.ps1 failed" }

function Wait-Url($url, $seconds) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) {
        try { $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3; if ($r.StatusCode -eq 200) { return $true } } catch { Start-Sleep 1 }
    }
    return $false
}
$apiUp = Wait-Url "http://localhost:8000/healthz" $TimeoutSeconds
$webUp = $true
if (-not $NoWeb) { $webUp = Wait-Url "http://localhost:5173/" $TimeoutSeconds }

Write-Host ""
if ($apiUp) { Write-Host "API   http://localhost:8000/healthz  (docs: http://localhost:8000/docs)" -ForegroundColor Green }
else { Write-Host "API did not answer within ${TimeoutSeconds}s. See runs\.dev_logs\api.err.log" -ForegroundColor Red }
if (-not $NoWeb) {
    if ($webUp) { Write-Host "WEB   http://localhost:5173   (header badge should read LIVE BACKEND)" -ForegroundColor Green }
    else { Write-Host "Web did not answer within ${TimeoutSeconds}s. See runs\.dev_logs\web.err.log" -ForegroundColor Red }
}

if ($Inject) {
    Write-Host "`nInjecting fault '$Inject' ..." -ForegroundColor Cyan
    & $py -m chaos inject $Inject
}

Write-Host @"

Next:
  Chaos Console      http://localhost:5173/chaos      (pick a fault, Inject, watch the agent)
  CLI inject         .\.venv\Scripts\python -m chaos inject schema_rename_column
  CLI investigate    .\.venv\Scripts\python -m agent investigate --alert-id <alr_id> --out runs/
  Offline (no key)   add --llm fake to the investigate command
  Logs               runs\.dev_logs\*.log
  Stop               .\scripts\stop.ps1
"@
