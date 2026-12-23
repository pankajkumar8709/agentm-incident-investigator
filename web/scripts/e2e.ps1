# Starts the live stack (temp platform dir, FakeLLM API, Vite in real mode), runs the Playwright smoke test, always stops the stack.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
& "$PSScriptRoot\e2e-stack.ps1" up
if ($LASTEXITCODE -ne 0) { exit 1 }
try { & node (Join-Path 'node_modules' '@playwright/test/cli.js') test --reporter=line; $code = $LASTEXITCODE } finally { & "$PSScriptRoot\e2e-stack.ps1" down }
exit $code

