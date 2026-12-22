# Creates Start menu and desktop shortcuts for Console Mode.
param([Parameter(Mandatory = $true)][string]$Exe,
      [string]$Arguments = "",
      [string]$Icon = "",
      [string]$WorkDir = "")
$ws = New-Object -ComObject WScript.Shell
if (-not $Icon) { $Icon = "$Exe,0" }
if (-not $WorkDir) { $WorkDir = Split-Path $Exe }
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
    $link = $ws.CreateShortcut((Join-Path $dir 'Console Mode.lnk'))
    $link.TargetPath = $Exe
    $link.Arguments = $Arguments
    $link.WorkingDirectory = $WorkDir
    $link.IconLocation = $Icon
    $link.Description = 'Use your PS5 controller to run your PC'
    $link.Save()
}
