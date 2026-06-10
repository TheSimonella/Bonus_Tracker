@echo off
setlocal
title Bank Bonus Tracker
cd /d "%~dp0"

REM ============================================================
REM  Step 1 - Virtual environment
REM ============================================================
if exist "venv\Scripts\activate.bat" goto step2
echo [SETUP] Creating virtual environment...
python -m venv venv
if errorlevel 1 goto err_venv

:step2
call venv\Scripts\activate.bat

REM ============================================================
REM  Step 2 - Install dependencies
REM ============================================================
if exist "venv\Lib\site-packages\flask" goto step3
echo [SETUP] Installing dependencies, this takes a moment...
pip install -r requirements.txt
if errorlevel 1 goto err_pip

:step3
REM ============================================================
REM  Step 3 - Initialize migrations and generate initial schema
REM ============================================================
if exist "migrations\env.py" goto step4
echo [SETUP] Initializing database migrations...
flask --app run.py db init
if errorlevel 1 goto err_dbinit
echo [SETUP] Generating initial schema...
flask --app run.py db migrate -m "initial"
if errorlevel 1 goto err_dbmigrate

:step4
REM ============================================================
REM  Step 4 - Apply pending migrations
REM ============================================================
echo [DB] Applying migrations...
flask --app run.py db upgrade
if errorlevel 1 goto err_dbupgrade

REM ============================================================
REM  Step 5 - Seed data once
REM ============================================================
if exist "instance\setup.done" goto launch
echo [SETUP] Loading initial offers and DD methods...
python -m seeds.import_doc
python -m seeds.dd_methods
echo Setup completed %date% %time%> "instance\setup.done"
echo [SETUP] First-time setup complete.
echo.

:launch
echo.
echo  ============================================
echo   Bank Bonus Tracker - http://localhost:7432
echo   Press Ctrl+C to stop.
echo  ============================================
echo.

start /min "" cmd /c "timeout /t 3 /nobreak >nul & start http://localhost:7432"

python run.py

echo.
echo [STOPPED] Flask exited.
pause
goto :eof

:err_venv
echo.
echo [ERROR] Could not create virtual environment.
echo         Make sure Python 3.11+ is installed and on your PATH.
echo.
pause
goto :eof

:err_pip
echo.
echo [ERROR] pip install failed. See output above.
echo.
pause
goto :eof

:err_dbinit
echo.
echo [ERROR] flask db init failed. See output above.
echo.
pause
goto :eof

:err_dbmigrate
echo.
echo [ERROR] flask db migrate failed. See output above.
echo.
pause
goto :eof

:err_dbupgrade
echo.
echo [ERROR] flask db upgrade failed. See output above.
echo.
pause
goto :eof
