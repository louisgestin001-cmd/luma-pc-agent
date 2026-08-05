@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Lance d'abord INSTALLER_LUMA.bat
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "diagnose_luma.py" --online
pause
