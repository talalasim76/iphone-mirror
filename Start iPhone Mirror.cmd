@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Setup is missing. Follow step 1 in README.md first.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m mirror
