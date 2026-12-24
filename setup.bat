@echo off
rem Installs the Python parts next to the program. Safe to run again.
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto parts
py -3 -m venv .venv 2>nul || python -m venv .venv 2>nul
if not exist .venv\Scripts\python.exe (
  echo.
  echo Python 3.10 or newer was not found.
  echo Install it from https://www.python.org/downloads/ then run setup.bat again.
  pause
  exit /b 1
)
:parts
.venv\Scripts\python -c "import cryptography,websockets,certifi" 2>nul && exit /b 0
echo Installing Python packages, please wait...
.venv\Scripts\python -m pip install -q "cryptography>=42" "websockets>=15,<18" certifi
if errorlevel 1 (echo Install failed. Check the internet connection and run setup.bat again. & pause & exit /b 1)
