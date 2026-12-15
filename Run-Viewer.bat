@echo off
setlocal
cd /d "%~dp0viewer"
if errorlevel 1 goto directory_failed

where node >nul 2>&1
if errorlevel 1 goto missing_node
where npm.cmd >nul 2>&1
if errorlevel 1 goto missing_node
where cargo >nul 2>&1
if errorlevel 1 goto missing_rust
where rustc >nul 2>&1
if errorlevel 1 goto missing_rust

if exist "node_modules\.bin\tauri.cmd" if exist "node_modules\.bin\vite.cmd" if exist "node_modules\.bin\tsc.cmd" goto dependencies_ready
echo Installing viewer dependencies...
call npm.cmd ci --no-audit --no-fund --fetch-retries=1 --fetch-timeout=20000
if errorlevel 1 goto install_failed

:dependencies_ready
if /i "%~1"=="build" goto build_viewer
echo Starting OGTEX Viewer...
echo The first launch may take several minutes to compile.
call npm.cmd run tauri dev
if errorlevel 1 goto run_failed
exit /b 0

:build_viewer
echo Building OGTEX Viewer...
call npm.cmd run tauri build -- --no-bundle
if errorlevel 1 goto run_failed
echo.
echo Executable: %CD%\src-tauri\target\release\ogtex-viewer.exe
pause
exit /b 0

:directory_failed
echo Could not find the viewer directory.
goto failed
:missing_node
echo Node.js and npm are required. Install Node.js and try again.
goto failed
:missing_rust
echo Rust and Cargo are required. Install Rust and try again.
goto failed
:install_failed
echo Dependency installation failed. Check your internet connection and npm output.
goto failed
:run_failed
echo Viewer launch or build failed. Check the output above.
goto failed
:failed
pause
exit /b 1
