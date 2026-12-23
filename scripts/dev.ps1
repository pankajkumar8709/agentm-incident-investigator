# One-command dev launcher: platform (up) + API (:8000) + web dev server (:5173, only if web/ exists).
# Stop everything with scripts\stop.ps1. PIDs are kept in runs\.dev_pids.json (git-ignored).
param([int]$Seed = 42, [int]$CycleSeconds = 15, [switch]$NoWeb)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Missing $py. Create the venv first." }
if (-not $env:PLATFORM_DATA_DIR) { $env:PLATFORM_DATA_DIR = Join-Path $root "platform_data" }
New-Item -ItemType Directory -Force (Join-Path $root "runs") | Out-Null
$pidFile = Join-Path $root "runs\.dev_pids.json"
if (Test-Path $pidFile) { Write-Host "Already started? Run scripts\stop.ps1 first ($pidFile exists)."; exit 1 }
$logs = Join-Path $root "runs\.dev_logs"; New-Item -ItemType Directory -Force $logs | Out-Null

function Start-Svc($name, $file, $argList, $dir) {
    $p = Start-Process -FilePath $file -ArgumentList $argList -WorkingDirectory $dir -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logs "$name.out.log") -RedirectStandardError (Join-Path $logs "$name.err.log")
    Write-Host ("started {0,-8} pid {1}" -f $name, $p.Id)
    return $p.Id
}

$pids = @{}
# The platform initialises itself on first start (about 5 s). Wait for its clock/db before the API starts reading.
$pids.platform = Start-Svc "platform" $py "-m dataplatform up --seed $Seed --cycle-seconds $CycleSeconds" $root
for ($i = 0; $i -lt 60 -and -not (Test-Path (Join-Path $env:PLATFORM_DATA_DIR "state\orchestrator.db")); $i++) { Start-Sleep 1 }
$pids.api = Start-Svc "api" $py "-m api" $root

$web = Join-Path $root "web"
if (-not $NoWeb -and (Test-Path (Join-Path $web "package.json"))) {
    $npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue)
    if ($npm) {
        if (-not (Test-Path (Join-Path $web "node_modules"))) { Write-Host "web/node_modules missing: run 'npm install' in web/" }
        $pids.web = Start-Svc "web" $npm.Source "run dev" $web
    } else { Write-Host "npm not found: skipping web" }
} else { Write-Host "web/ not present (or -NoWeb): skipping web dev server" }

$pids | ConvertTo-Json | Set-Content $pidFile
Write-Host "API http://localhost:8000   web http://localhost:5173   logs $logs"
Write-Host "Stop with: .\scripts\stop.ps1"
