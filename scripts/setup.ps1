<#
.SYNOPSIS
  One-command setup for AgentM on Windows: .venv, Python deps, web/ npm deps, .env check.
.DESCRIPTION
  Safe to re-run. Never prints the contents of .env. Needs Python 3.11+ (developed on 3.13), Node 20+ (developed on 22),
  and git on PATH (the platform builds real git repos and the agent reads them).
.EXAMPLE
  .\scripts\setup.ps1
  .\scripts\setup.ps1 -SkipWeb          # Python only
#>
param([switch]$SkipWeb, [switch]$SkipPython)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Step($m) { Write-Host "`n== $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "   ok   $m" -ForegroundColor Green }
function Warn($m) { Write-Host "   WARN $m" -ForegroundColor Yellow }
function Fail($m) { Write-Host "   FAIL $m" -ForegroundColor Red; exit 1 }

Step "Tools"
$git = Get-Command git -ErrorAction SilentlyContinue
if ($git) { Ok (& git --version) } else { Fail "git not found on PATH. Install Git for Windows." }

$venvPy = Join-Path $root ".venv\Scripts\python.exe"
if (-not $SkipPython) {
    if (-not (Test-Path $venvPy)) {
        Step "Creating .venv"
        $launcher = $null
        if (Get-Command py -ErrorAction SilentlyContinue) {
            foreach ($v in "3.13", "3.12", "3.11") { & py "-$v" -c "import sys" 2>$null; if ($LASTEXITCODE -eq 0) { $launcher = @("py", "-$v"); break } }
        }
        if (-not $launcher -and (Get-Command python -ErrorAction SilentlyContinue)) { $launcher = @("python") }
        if (-not $launcher) { Fail "Python 3.11+ not found. Install Python 3.13 from python.org." }
        $exe = $launcher[0]; $rest = @(); if ($launcher.Count -gt 1) { $rest = $launcher[1..($launcher.Count - 1)] }
        & $exe @rest -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
        if ($LASTEXITCODE -ne 0) { Fail "Python 3.11+ required." }
        & $exe @rest -m venv (Join-Path $root ".venv")
        if ($LASTEXITCODE -ne 0) { Fail "venv creation failed" }
    }
    Ok (& $venvPy --version)

    Step "Installing Python dependencies (requirements.txt)"
    & $venvPy -m pip install --disable-pip-version-check -q --upgrade pip
    & $venvPy -m pip install --disable-pip-version-check -q -r (Join-Path $root "requirements.txt")
    if ($LASTEXITCODE -ne 0) { Fail "pip install failed" }
    & $venvPy -m pip check
    if ($LASTEXITCODE -ne 0) { Warn "pip check reported conflicts (see above)" } else { Ok "dependencies consistent" }

    Step "Smoke checks"
    & $venvPy -c "import agent.graph, api.app, eval.harness, chaos.core, dataplatform.config; print('imports ok')"
    if ($LASTEXITCODE -ne 0) { Fail "import smoke test failed" }
    & $venvPy -m agent playbooks | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "python -m agent playbooks failed" }
    Ok "agent CLI and playbook registry load"
} elseif (-not (Test-Path $venvPy)) { Warn ".venv missing and -SkipPython given" }

if (-not $SkipWeb) {
    Step "Installing web dependencies (web/)"
    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npm) { Warn "npm not found. Install Node 20+ to use the 3D UI. The agent, API and eval work without it." }
    else {
        Ok ("node " + (& node --version) + ", npm " + (& npm.cmd --version))
        Push-Location (Join-Path $root "web")
        try {
            # cmd /c: npm prints warnings on stderr; under ErrorActionPreference=Stop PowerShell would turn them into a terminating error.
            if ((Test-Path "package-lock.json") -and -not (Test-Path "node_modules")) { cmd /c "npm.cmd ci --no-audit --no-fund 2>&1" | Select-Object -Last 3 | Out-Host }
            else { cmd /c "npm.cmd install --no-audit --no-fund 2>&1" | Select-Object -Last 3 | Out-Host }
            if ($LASTEXITCODE -ne 0) { Fail "npm install failed" }
        } finally { Pop-Location }
        Ok "web/node_modules ready"
    }
}

Step ".env"
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
    if (Test-Path (Join-Path $root ".env.example")) { Copy-Item (Join-Path $root ".env.example") $envFile }
    Warn ".env was missing; copied from .env.example. Put your key in .env (GROQ_API_KEY=...)."
}
$keyLine = Get-Content $envFile -ErrorAction SilentlyContinue | Where-Object { $_ -match '^\s*GROQ_API_KEY\s*=\s*\S+' } | Select-Object -First 1
if ($keyLine -and ($keyLine -notmatch '=\s*(your[-_ ]?key|changeme|xxx+|<.*>)\s*$')) { Ok "GROQ_API_KEY is set in .env (value not shown)" }
else { Warn "GROQ_API_KEY is not set in .env. Real LLM runs will fail; '--llm fake' runs, tests and the UI mock still work." }

Write-Host "`nSetup finished. Next: .\scripts\run_demo.ps1" -ForegroundColor Cyan
