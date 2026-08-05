@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Lance d'abord INSTALLER_LUMA.bat
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "run_luma.py" --config config.toml
pause
