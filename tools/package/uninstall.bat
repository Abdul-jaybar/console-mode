@echo off
title Uninstall Console Mode
taskkill /im "Console Mode.exe" /f >nul 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match 'ConsoleMode' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v ConsoleMode /f >nul 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Console Mode.lnk" >nul 2>nul
for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do del "%%D\Console Mode.lnk" >nul 2>nul
timeout /t 1 /nobreak >nul
if exist "%LOCALAPPDATA%\Programs\Console Mode" rmdir /s /q "%LOCALAPPDATA%\Programs\Console Mode"
echo Console Mode is uninstalled. Your settings are still in %APPDATA%\ConsoleMode if you reinstall.
pause
