# Runs the backend (FastAPI) and keeps it running: shows its output in this window and appends it to
# logs\backend.log, restarts it if it stops, and restarts it when a .py file under backend\app changes
# (so it never runs old code). Used by start.ps1 / run_api.cmd; can also be run alone:
#   powershell -ExecutionPolicy Bypass -File backend\run_api.ps1 -Port 8020
# Not uvicorn --reload: on Windows its restart sends Ctrl+C to the whole console window, which also
# killed this script and any terminal the server ran in.
param([int]$Port = 8000)

$backend = $PSScriptRoot
$py = Join-Path $backend '.venv\Scripts\python.exe'
$logDir = Join-Path (Split-Path $backend -Parent) 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir 'backend.log'
$out = Join-Path $logDir 'backend.run.out'  # this run's raw output, copied line by line into backend.log
$err = Join-Path $logDir 'backend.run.err'

$Host.UI.RawUI.WindowTitle = "Omran backend :$Port (log: logs\backend.log)"
$env:PYTHONUNBUFFERED = '1'

function Write-Log([string]$line) { Write-Host $line; Add-Content -Path $log -Encoding utf8 -Value $line }
function Get-CodeStamp { (Get-ChildItem (Join-Path $backend 'app') -Recurse -Filter *.py | Measure-Object LastWriteTime -Maximum).Maximum }

# reads the lines added to a file since the last call (the server keeps the file open, so share it)
$pos = @{}
function Read-New([string]$path) {
  if (-not (Test-Path $path)) { return }
  $fs = [IO.File]::Open($path, 'Open', 'Read', 'ReadWrite')
  try {
    $fs.Seek([long]$pos[$path], 'Begin') | Out-Null
    $sr = New-Object IO.StreamReader($fs, [Text.Encoding]::UTF8)
    $text = $sr.ReadToEnd(); $pos[$path] = $fs.Position
  } finally { $fs.Close() }
  foreach ($l in ($text -split "`r?`n")) { if ($l) { Write-Log $l } }
}

while ($true) {
  $stamp = Get-CodeStamp
  Write-Log "===== $(Get-Date -Format s) starting backend on :$Port ====="
  $pos = @{ $out = 0; $err = 0 }
  $p = Start-Process -FilePath $py -WorkingDirectory $backend -NoNewWindow -PassThru `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--port', "$Port" `
    -RedirectStandardOutput $out -RedirectStandardError $err
  $why = $null
  while (-not $p.HasExited) {
    Start-Sleep -Milliseconds 700
    Read-New $out; Read-New $err
    if ((Get-CodeStamp) -gt $stamp) { $why = 'code changed'; Start-Sleep 1; & taskkill.exe /PID $p.Id /T /F | Out-Null; break }
  }
  $p.WaitForExit(); Read-New $out; Read-New $err
  if ($why) { Write-Log "===== $(Get-Date -Format s) ${why}: restarting =====" }
  else {
    Write-Log "===== $(Get-Date -Format s) backend stopped (exit code $($p.ExitCode)); restarting in 5 s ====="
    Start-Sleep 5
  }
}
