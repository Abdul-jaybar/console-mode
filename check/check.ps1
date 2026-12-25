$ErrorActionPreference='Continue'
$fail=0
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
function Shot($n){ $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object System.Drawing.Bitmap $b.Width,$b.Height; $g=[System.Drawing.Graphics]::FromImage($i); try{$g.CopyFromScreen(0,0,0,0,$i.Size); $i.Save("$pwd\$n.png")}catch{"no screenshot: $_"} }
function T($n,$ok){ if($ok){"PASS  $n"}else{"FAIL  $n"; $script:fail++} }
function Procs($m){ @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match $m }) }
$script:bn=0
function RunBat($f){ $script:bn++; $lg="$pwd\bat$($script:bn).log"; $q=Start-Process cmd.exe -ArgumentList "/c `"`"$pwd\$f`" < nul > `"$lg`" 2>&1`"" -PassThru -WindowStyle Hidden; if(-not $q.WaitForExit(60000)){"TIMEOUT $f"; $script:fail++}; $f2=[IO.File]::Open($lg,'Open','Read','ReadWrite'); (New-Object IO.StreamReader $f2).ReadToEnd(); $f2.Close() }
$L=$env:LOCALAPPDATA; $A=$env:APPDATA
$prog=[Environment]::GetFolderPath('Programs'); $desk=[Environment]::GetFolderPath('Desktop')
Expand-Archive check\old.zip old; Expand-Archive check\new.zip new
"--- old Console Mode 1.5"
New-Item -ItemType Directory -Force "$A\ConsoleMode\logos" | Out-Null
'{"config_version":3,"look":{"theme":"aurora"},"launcher":{"online_art":false}}' | Set-Content "$A\ConsoleMode\config.json"
Copy-Item "new\PCStation 1.6\files\app\assets\app.png" "$A\ConsoleMode\logos\Discord.png"
RunBat 'old\Console Mode 1.5\Install Console Mode.bat'
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v ConsoleMode /d "old" /f | Out-Null
Start-Sleep 6
Shot old
T "old 1.5 installed and running" (@(Procs 'ConsoleMode').Count -ge 1)
T "old shortcut there" (Test-Path "$prog\Console Mode.lnk")
if(Test-Path "$A\ConsoleMode\console-mode.log"){Get-Content "$A\ConsoleMode\console-mode.log" -Tail 15}
"--- new, old still running, direct start (handover)"
$r="new\PCStation 1.6\files"
"--- tests with the packaged Python (themes, settings, controller logic)"
& "$r\runtime\python.exe" check\run_tests.py; T "tests on Windows" ($LASTEXITCODE -eq 0)
"--- install PCStation"
RunBat 'new\PCStation 1.6\Install PCStation.bat'
Start-Sleep 9
T "PCStation running" (@(Procs 'PCStation').Count -ge 1)
T "old copy closed" (@(Procs 'ConsoleMode').Count -eq 0)
T "old program folder gone" (-not (Test-Path "$L\Programs\Console Mode"))
T "old shortcuts gone" (-not ((Test-Path "$prog\Console Mode.lnk") -or (Test-Path "$desk\Console Mode.lnk")))
$ws=New-Object -ComObject WScript.Shell
foreach($d in $prog,$desk){ $p="$d\PCStation.lnk"; T "shortcut in $d" (Test-Path $p); $k=$ws.CreateShortcut($p); "$($k.TargetPath) | $($k.Arguments) | $($k.IconLocation)"; T "shortcut target exists" ((Test-Path $k.TargetPath) -and (Test-Path $k.Arguments.Trim('"'))) }
T "settings came over" ((Get-Content "$A\PCStation\config.json" -Raw) -match 'aurora')
T "logo came over" (Test-Path "$A\PCStation\logos\Discord.png")
T "old settings kept" (Test-Path "$A\ConsoleMode\config.json")
$run=Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
"Run key: $($run.PCStation)"
T "start with Windows moved to the new name" ($run.PCStation -match 'PCStation.pyw' -and -not $run.ConsoleMode)
Shot home
"--- second start hands over to the running one"
$b4=@(Procs 'PCStation').Count
Start-Process $k.TargetPath -ArgumentList $k.Arguments; Start-Sleep 5
T "still one copy" (@(Procs 'PCStation').Count -eq $b4)
"--- log"; Get-Content "$A\PCStation\*.log"
T "no errors in the log" (-not (Select-String -Path "$A\PCStation\*.log" -Pattern 'ERROR|Traceback' -Quiet))
"--- uninstall"
RunBat 'new\PCStation 1.6\Uninstall PCStation.bat'
Start-Sleep 2
T "closed" (@(Procs 'PCStation').Count -eq 0)
T "program removed" (-not (Test-Path "$L\Programs\PCStation"))
T "shortcuts removed" (-not ((Test-Path "$prog\PCStation.lnk") -or (Test-Path "$desk\PCStation.lnk")))
$run=Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
T "startup entry removed" (-not $run.PCStation)
T "settings kept" (Test-Path "$A\PCStation\config.json")
"$fail failed"; exit $fail
