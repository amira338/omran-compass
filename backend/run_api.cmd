@echo off
rem Double-click (or "explorer.exe backend\run_api.cmd") to run the backend in its own window.
rem Port: first argument, default 8020. Output also goes to logs\backend.log.
set PORT=%1
if "%PORT%"=="" set PORT=8020
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_api.ps1" -Port %PORT%
