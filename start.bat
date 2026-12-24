@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
if exist .venv\Scripts\python.exe goto run
echo First start: installing...
py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist .venv\Scripts\python.exe (echo Python not found. Install it from python.org & pause & exit /b 1)
:run
.venv\Scripts\python -c "import cryptography,websockets,certifi" 2>nul || .venv\Scripts\python -m pip install -q "cryptography>=42" "websockets>=15,<18" certifi || (echo Install failed & pause & exit /b 1)
.venv\Scripts\python musealive.py
pause
