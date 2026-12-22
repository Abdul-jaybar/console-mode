@echo off
title Uninstall Console Mode
taskkill /im "Console Mode.exe" /f >nul 2>nul
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v ConsoleMode /f >nul 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Console Mode.lnk" >nul 2>nul
for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do del "%%D\Console Mode.lnk" >nul 2>nul
if exist "%LOCALAPPDATA%\Programs\Console Mode" rmdir /s /q "%LOCALAPPDATA%\Programs\Console Mode"
echo Console Mode is uninstalled. Your settings are still in %APPDATA%\ConsoleMode if you reinstall.
pause
