@echo off
title Install Console Mode
cd /d "%~dp0"
echo.
echo   Installing Console Mode VERSION ...
echo.
set "DEST=%LOCALAPPDATA%\Programs\Console Mode"
rem Close any Console Mode that is running, old versions included.
taskkill /im "Console Mode.exe" /f >nul 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match 'ConsoleMode' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 2 /nobreak >nul
robocopy "files" "%DEST%" /MIR /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo   Some files could not be replaced. Close Console Mode from the icon by the clock,
  echo   then run this again.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%DEST%\app\tools\make_shortcuts.ps1" -Exe "%DEST%\runtime\pythonw.exe" -Arguments "\"%DEST%\app\ConsoleMode.pyw\"" -Icon "%DEST%\app\assets\app.ico,0" -WorkDir "%DEST%\app"
echo   Done. Console Mode is in your Start menu and on your desktop.
echo   Opening it now...
start "" "%DEST%\runtime\pythonw.exe" "%DEST%\app\ConsoleMode.pyw"
timeout /t 3 >nul
