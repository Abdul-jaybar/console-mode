@echo off
title PCStation setup
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
  echo Python 3.10 or newer is needed. Install Python 3.12 from python.org and tick "Add python.exe to PATH", then try again.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Making a private Python folder for PCStation...
  %PY% -m venv .venv
)
echo Installing what PCStation needs. This takes a few minutes the first time...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Something went wrong while installing. Scroll up to see the error.
  pause
  exit /b 1
)
echo.
echo All set.
if /i "%~1"=="auto" exit /b 0
echo Double-click "Start PCStation from source.bat" to run it.
pause
