@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   SpecInfo PhoneWipe — USB-C Phone Audit, Wipe ^& Zebra 50x25mm
echo   Open Source (MIT) • Offline • Zero Security Bypasses
echo ============================================================
echo.

if exist "runtime\python.exe" (
    echo Starting SpecInfo PhoneWipe using bundled portable Python runtime...
    "runtime\python.exe" app.py --app-window %*
    if errorlevel 1 pause
    exit /b %errorlevel%
)

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3 not found in PATH and no bundled runtime\ folder present.
    echo Install Python 3.10+ from https://www.python.org/downloads/windows/
    pause
    exit /b 1
)

if not exist "bin\platform-tools\adb.exe" (
    where adb >nul 2>nul
    if errorlevel 1 (
        echo [INFO] ADB not found locally. Demo Lab will still work!
        echo [TIP]  Run: python scripts\fetch_platform_tools.py
        echo        to download official Google ADB/Fastboot into .\bin\platform-tools\
        echo.
    )
)

echo Starting local server on http://127.0.0.1:8765 ...
python app.py --app-window %*
pause
