# Brings the full stack up for browser tests (or tears it down): live platform in a TEMP data dir, API with the FakeLLM
# (no Groq calls), Vite dev server in real-backend mode. Never touches ./platform_data or ./runs.
#   .\scripts\e2e-stack.ps1 up   [-Seed 42] [-CycleSeconds 6]
#   .\scripts\e2e-stack.ps1 down
param([Parameter(Mandatory, Position = 0)][ValidateSet("up", "down")][string]$Action, [int]$Seed = 42, [int]$CycleSeconds = 6,
      [int]$Port = 5173, [int]$ApiPort = 8000, [switch]$Real)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$py = Join-Path $root ".venv\Scripts\python.exe"
$t = Join-Path $env:TEMP "agentm_e2e"
$pidFile = Join-Path $t "pids.json"

function Stop-Tree($id) { if ($id) { & taskkill /PID $id /T /F 2>&1 | Out-Null } }
function Stop-Port($p) { Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Tree $_.OwningProcess } }

if ($Action -eq "down") {
    if (Test-Path $pidFile) { $p = Get-Content $pidFile | ConvertFrom-Json; Stop-Tree $p.web; Stop-Tree $p.api; Stop-Tree $p.platform; Remove-Item $pidFile }
    Stop-Port $Port; Stop-Port $ApiPort
    Write-Host "stack stopped"; exit 0
}

if (Test-Path $pidFile) { & $PSCommandPath down }
Stop-Port $Port; Stop-Port $ApiPort
if (Test-Path $t) { Remove-Item $t -Recurse -Force -ErrorAction SilentlyContinue }
New-Item -ItemType Directory -Force $t | Out-Null
$env:PLATFORM_DATA_DIR = Join-Path $t "platform"
$env:API_RUNS_DIR = Join-Path $t "runs"
$env:CHAOS_SEALED_DIR = Join-Path $t "sealed"   # keep chaos truth/undo files out of the shared chaos/sealed
if (-not $Real) { $env:AGENT_LLM = "fake"; $env:GROQ_API_KEY = "" }  # -Real: use the Groq key from .env
$env:API_PORT = "$ApiPort"

$plat = Start-Process $py "-m dataplatform up --seed $Seed --cycle-seconds $CycleSeconds" -WorkingDirectory $root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput "$t\platform.out" -RedirectStandardError "$t\platform.err"
for ($i = 0; $i -lt 90 -and -not (Test-Path (Join-Path $env:PLATFORM_DATA_DIR "state\orchestrator.db")); $i++) { Start-Sleep 1 }
Start-Sleep 3
$api = Start-Process $py "-m api" -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput "$t\api.out" -RedirectStandardError "$t\api.err"

$env:VITE_USE_MOCK = "false"; $env:VITE_API_BASE = "http://localhost:$ApiPort"
$web = Start-Process npm.cmd "run dev -- --port $Port --strictPort" -WorkingDirectory (Join-Path $root "web") -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput "$t\web.out" -RedirectStandardError "$t\web.err"
@{ platform = $plat.Id; api = $api.Id; web = $web.Id } | ConvertTo-Json | Set-Content $pidFile

$ok = $false
for ($i = 0; $i -lt 60 -and -not $ok; $i++) {
    try {
        $h = Invoke-WebRequest "http://localhost:$ApiPort/platform/health" -UseBasicParsing -TimeoutSec 3
        $w = Invoke-WebRequest "http://localhost:$Port/" -UseBasicParsing -TimeoutSec 3
        $ok = $h.StatusCode -eq 200 -and $w.StatusCode -eq 200
    } catch { Start-Sleep 1 }
}
if (-not $ok) { Write-Host "stack did not come up; see $t\*.err"; exit 1 }
Write-Host "stack up: web http://localhost:$Port  api http://localhost:$ApiPort  data $env:PLATFORM_DATA_DIR  logs $t"

exit 0
