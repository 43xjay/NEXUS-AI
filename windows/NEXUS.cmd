@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" (
  echo Please extract the entire ZIP before starting NEXUS.
  pause
  exit /b 1
)
"runtime\python.exe" -B -m server.windows
if errorlevel 1 pause
