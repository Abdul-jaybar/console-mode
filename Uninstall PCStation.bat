@echo off
title Uninstall PCStation
taskkill /im "PCStation.exe" /f >nul 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match 'PCStation|ConsoleMode' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
for %%N in (PCStation ConsoleMode) do reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v %%N /f >nul 2>nul
powershell -NoProfile -Command "foreach ($d in 'Programs','Desktop') { foreach ($n in 'PCStation','Console Mode') { Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath($d)) ($n + '.lnk')) -ErrorAction SilentlyContinue } }"
ping -n 2 127.0.0.1 >nul
if exist "%LOCALAPPDATA%\Programs\PCStation" rmdir /s /q "%LOCALAPPDATA%\Programs\PCStation"
if exist "%LOCALAPPDATA%\Programs\Console Mode" rmdir /s /q "%LOCALAPPDATA%\Programs\Console Mode"
echo PCStation is uninstalled. Your settings are still in %APPDATA%\PCStation if you reinstall.
pause
