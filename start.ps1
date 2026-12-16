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

Start-Process -FilePath $py -WorkingDirectory (Join-Path $root 'backend') `
  -ArgumentList '-m', 'uvicorn', 'app.main:app', '--port', "$ApiPort"

$web = "`$env:API_PROXY_TARGET='http://127.0.0.1:$ApiPort'; npx vite --port $WebPort --strictPort"
Start-Process -FilePath 'powershell.exe' -WorkingDirectory (Join-Path $root 'frontend') `
  -ArgumentList '-NoExit', '-Command', $web

Write-Host "Open http://localhost:$WebPort  (the first analysis can take ~20 seconds while the server warms up)."
