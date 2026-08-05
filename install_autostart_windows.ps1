$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Pythonw = Join-Path $Root ".venv\Scripts\pythonw.exe"
$Script = Join-Path $Root "run_gui.py"
if (-not (Test-Path $Pythonw)) { throw "Installe d'abord Luma avec INSTALLER_LUMA.bat" }
$Action = New-ScheduledTaskAction -Execute $Pythonw -Argument ('"' + $Script + '"') -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName "LumaLocalAgent" -Action $Action -Trigger $Trigger -Settings $Settings -Description "Luma persistent local AI companion" -Force | Out-Null
Write-Host "Luma demarrera automatiquement a ta prochaine ouverture de session."
