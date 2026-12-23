# Starts Omran Compass locally: the backend (FastAPI) and the frontend (Vite), each in its own window.
# Usage (PowerShell, from this folder):
#   .\start.ps1                              # backend :8000, site http://localhost:5173
#   .\start.ps1 -ApiPort 8020 -WebPort 5190  # other ports
# Close the two windows to stop. Nothing about the user is stored.
param([int]$ApiPort = 8000, [int]$WebPort = 5173)

$root = $PSScriptRoot
$py = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Error "backend\.venv not found. Create it first (see README: python -m venv .venv, then pip install -r requirements.txt)."; exit 1 }
if (-not (Test-Path (Join-Path $root 'frontend\node_modules'))) {
  Write-Host 'Installing frontend packages (first run only)...'
  Push-Location (Join-Path $root 'frontend'); npm install; Pop-Location
}

# backend in its own window (auto-reload on code changes); its output also goes to logs\backend.log
# (started through Explorer so it does not close when the terminal or tool that ran this script ends)
if ($ApiPort -eq 8020) { Start-Process -FilePath 'explorer.exe' -ArgumentList "`"$(Join-Path $root 'backend\run_api.cmd')`"" }
else {  # Explorer passes no arguments (run_api.cmd defaults to 8020): other ports start directly from here
  Start-Process -FilePath 'powershell.exe' -WorkingDirectory (Join-Path $root 'backend') `
    -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $root 'backend\run_api.ps1'), '-Port', "$ApiPort"
}

$web = "`$env:API_PROXY_TARGET='http://127.0.0.1:$ApiPort'; npx vite --port $WebPort --strictPort"
Start-Process -FilePath 'powershell.exe' -WorkingDirectory (Join-Path $root 'frontend') `
  -ArgumentList '-NoExit', '-Command', $web

# wait for the backend; say clearly if it did not come up (otherwise the site only shows an error)
$ok = $false
foreach ($i in 1..60) {
  try { $h = Invoke-RestMethod "http://127.0.0.1:$ApiPort/api/health" -TimeoutSec 2; $ok = $true; break } catch { Start-Sleep 1 }
}
if ($ok) { Write-Host "Backend up on :$ApiPort (code loaded at $($h.started_at))." -ForegroundColor Green }
else { Write-Warning "Backend on :$ApiPort did not answer within 60 s. Look at its window for the error." }

Write-Host "Open http://localhost:$WebPort  (the first analysis can take ~20 seconds while the server warms up)."
