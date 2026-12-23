# Stops what scripts\dev.ps1 started (process trees), then asks the platform to shut down cleanly.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
$pidFile = Join-Path $root "runs\.dev_pids.json"
if (-not $env:PLATFORM_DATA_DIR) { $env:PLATFORM_DATA_DIR = Join-Path $root "platform_data" }

# platform first: `down` sets a stop flag so the loop exits between cycles
if (Test-Path $py) { & $py -m dataplatform down 2>&1 | Out-Host }
if (Test-Path $pidFile) {
    $pids = Get-Content $pidFile -Raw | ConvertFrom-Json
    foreach ($n in "web", "api", "platform") {
        $id = $pids.$n
        if ($id -and (Get-Process -Id $id -ErrorAction SilentlyContinue)) {
            & taskkill /PID $id /T /F | Out-Null
            Write-Host "stopped $n (pid $id)"
        }
    }
    Remove-Item $pidFile -Force
} else { Write-Host "no $pidFile; nothing else to stop" }
