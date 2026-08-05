@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Luma n'est pas encore installe.
  echo Double-clique sur INSTALLER_LUMA.bat.
  pause
  exit /b 1
)
start "Luma" ".venv\Scripts\pythonw.exe" "run_gui.py"
