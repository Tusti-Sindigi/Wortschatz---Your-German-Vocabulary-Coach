@echo off
title Wortschatz Windows Setup

if not exist "%~dp0setup.ps1" (
    echo.
    echo ==========================================================
    echo   Please EXTRACT the entire ZIP file first!
    echo ==========================================================
    echo.
    echo   You opened install.bat directly from inside the ZIP.
    echo   1. Close this window and the ZIP preview.
    echo   2. Right-click the downloaded .zip file -^> "Extract All..."
    echo   3. Open the extracted folder.
    echo   4. Double-click install.bat inside that folder.
    echo.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Setup encountered an error. Press any key to close.
    pause >nul
)
