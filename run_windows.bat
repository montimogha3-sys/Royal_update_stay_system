@echo off
setlocal
title Royal Stay - Hotel Management System
cd /d "%~dp0"

echo ==========================================
echo       ROYAL STAY - HOTEL MANAGEMENT
echo ==========================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON=py"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo ERROR: Python is not installed or not added to PATH.
        echo Install Python from https://www.python.org/downloads/
        echo During installation, select "Add Python to PATH".
        pause
        exit /b 1
    )
    set "PYTHON=python"
)

echo Installing project requirements...
%PYTHON% -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Could not install requirements.
    pause
    exit /b 1
)

echo.
echo Starting Royal Stay...
%PYTHON% -m streamlit run app.py
if errorlevel 1 (
    echo.
    echo The application could not start. Check the error above.
    pause
    exit /b 1
)

endlocal
