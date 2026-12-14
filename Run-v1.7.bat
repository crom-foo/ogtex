@echo off
cd /d "%~dp0"
if "%~1"=="" (
  echo Usage: Run-v1.7.bat texture1.png [texture2.png ...]
  pause
  exit /b 2
)
python run_v17.py %*
if errorlevel 1 pause
