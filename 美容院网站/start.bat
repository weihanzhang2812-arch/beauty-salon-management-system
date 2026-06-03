@echo off
title Beauty Salon Management System

echo ========================================
echo   Beauty Salon Management System
echo ========================================
echo.

echo [1/3] Installing dependencies...
pip install -r requirements.txt -q
if %errorlevel% neq 0 (
    echo Failed to install dependencies
    pause
    exit /b 1
)
echo Done.
echo.

echo [2/3] Initializing database...
python init_db.py
if %errorlevel% neq 0 (
    echo Database init failed - check config.py
    pause
    exit /b 1
)
echo.

echo ========================================
echo   Server starting...
echo   http://127.0.0.1:5000
echo.
echo   Test accounts (password: 123456)
echo   Customer  : 13800138001
echo   Beautician: 13900139001
echo   Reception : 13900139002
echo   Manager   : 13900139000
echo.
echo   Press Ctrl+C to stop
echo ========================================
echo.

python app.py
pause
