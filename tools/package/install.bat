@echo off
title Install PCStation
cd /d "%~dp0"
echo.
echo   Installing PCStation VERSION ...
echo.
if not exist "files\app\PCStation.pyw" (
  echo   The files folder is missing. Right-click the zip, pick Extract All, then run
  echo   Install PCStation from the new folder.
  pause
  exit /b 1
)
set "DEST=%LOCALAPPDATA%\Programs\PCStation"
rem PCStation was called Console Mode before version 1.6.
set "OLD=%LOCALAPPDATA%\Programs\Console Mode"
rem Close any copy that is running, old versions included.
taskkill /im "PCStation.exe" /f >nul 2>nul
taskkill /im "Console Mode.exe" /f >nul 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match 'PCStation|ConsoleMode' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
ping -n 3 127.0.0.1 >nul
robocopy "files" "%DEST%" /MIR /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo   Some files could not be replaced. Close PCStation from the icon by the clock,
  echo   then run this again.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%DEST%\app\tools\make_shortcuts.ps1" -Exe "%DEST%\runtime\pythonw.exe" -Arguments "\"%DEST%\app\PCStation.pyw\"" -Icon "%DEST%\app\assets\app.ico,0" -WorkDir "%DEST%\app"
rem Take away the old Console Mode program and shortcuts. Its settings stay, and PCStation copies them.
if exist "%OLD%" rmdir /s /q "%OLD%"
echo   Done. PCStation is in your Start menu and on your desktop.
echo   Opening it now...
start "" "%DEST%\runtime\pythonw.exe" "%DEST%\app\PCStation.pyw"
ping -n 4 127.0.0.1 >nul
