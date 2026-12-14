@echo off
cd /d "%~dp0"
py -3 -c "import cv2,numpy" >nul 2>&1
if errorlevel 1 (
 py -3 -m pip install numpy opencv-python
 if errorlevel 1 goto failed
)
py -3 app.py
if errorlevel 1 goto failed
exit /b
:failed
pause
