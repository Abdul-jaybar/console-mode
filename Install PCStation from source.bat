@echo off
title Install PCStation from source
rem For developers. Most people want the ready-made zip from the Releases page.
cd /d "%~dp0"
echo Step 1 of 3: getting everything PCStation needs...
call setup.bat auto
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip install --upgrade pyinstaller
echo.
echo Step 2 of 3: building PCStation.exe (a few minutes)...
if exist build rmdir /s /q build
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name "PCStation" --icon "assets\app.ico" --add-data "assets;assets" --collect-all uiautomation --collect-all comtypes --collect-submodules pycaw "PCStation.pyw"
if errorlevel 1 (
  echo Building the app failed. Scroll up to see why.
  pause
  exit /b 1
)
echo.
echo Step 3 of 3: installing it and adding shortcuts...
set "DEST=%LOCALAPPDATA%\Programs\PCStation"
echo Closing any PCStation that is still running (old versions too)...
taskkill /im "PCStation.exe" /f >nul 2>nul
taskkill /im "Console Mode.exe" /f >nul 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match 'PCStation|ConsoleMode' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 2 /nobreak >nul
robocopy "dist\PCStation" "%DEST%" /MIR /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo Some files could not be replaced. Close PCStation from the icon by the clock, then run this again.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\make_shortcuts.ps1" -Exe "%DEST%\PCStation.exe"
if exist "%LOCALAPPDATA%\Programs\Console Mode" rmdir /s /q "%LOCALAPPDATA%\Programs\Console Mode"
echo.
echo Done. PCStation is in your Start menu and on your desktop.
echo The version number shows at the bottom left of the home screen.
choice /c YN /m "Open PCStation now"
if errorlevel 2 exit /b 0
start "" "%DEST%\PCStation.exe"
