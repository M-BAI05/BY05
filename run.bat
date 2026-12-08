@echo off
setlocal
cd /d "%~dp0"
set "PY_FALLBACK=C:\Users\Administrator\AppData\Local\Programs\Python\Python314\python.exe"

where python >nul 2>nul
if %errorlevel%==0 (
    python main.py
    exit /b %errorlevel%
)

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 main.py
    exit /b %errorlevel%
)

if exist "%PY_FALLBACK%" (
    "%PY_FALLBACK%" main.py
    exit /b %errorlevel%
)

echo Python interpreter not found.
pause
exit /b 1
