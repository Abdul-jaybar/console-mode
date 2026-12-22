@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  call setup.bat auto
  if errorlevel 1 exit /b 1
)
echo Console Mode with a visible log window (close this window to stop it).
".venv\Scripts\python.exe" "ConsoleMode.pyw" %*
pause
