$task = Get-ScheduledTask -TaskName "LumaLocalAgent" -ErrorAction SilentlyContinue
if ($task) {
    Unregister-ScheduledTask -TaskName "LumaLocalAgent" -Confirm:$false
    Write-Host "Demarrage automatique desactive."
} else {
    Write-Host "Aucune tache de demarrage automatique n'etait installee."
}
