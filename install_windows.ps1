param(
    [switch]$SkipSetup,
    [switch]$NoShortcut,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host ""
Write-Host "=== Installation de Luma 0.4 ===" -ForegroundColor Cyan

function Test-PythonCommand([string[]]$Command) {
    try {
        if ($Command.Count -eq 2) {
            & $Command[0] $Command[1] -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)"
        } else {
            & $Command[0] -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)"
        }
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

$Candidates = @()
if (Get-Command py -ErrorAction SilentlyContinue) {
    $Candidates += ,@("py", "-3.13")
    $Candidates += ,@("py", "-3.12")
    $Candidates += ,@("py", "-3.11")
    $Candidates += ,@("py", "-3")
}
if (Get-Command python -ErrorAction SilentlyContinue) {
    $Candidates += ,@("python")
}

$BasePython = $null
foreach ($Candidate in $Candidates) {
    if (Test-PythonCommand $Candidate) {
        $BasePython = $Candidate
        break
    }
}
if (-not $BasePython) {
    throw "Python 3.11 ou plus recent est requis. Installe-le depuis python.org en cochant 'Add Python to PATH', puis relance INSTALLER_LUMA.bat."
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creation de l'environnement Python..."
    if ($BasePython.Count -eq 2) {
        & $BasePython[0] $BasePython[1] -m venv .venv
    } else {
        & $BasePython[0] -m venv .venv
    }
    if ($LASTEXITCODE -ne 0) { throw "Impossible de creer l'environnement Python." }
}

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$VenvPythonw = Join-Path $Root ".venv\Scripts\pythonw.exe"

Write-Host "Ajout optionnel des notifications et de la zone de notification Windows..."
& $VenvPython -m pip install --disable-pip-version-check --quiet plyer pystray pillow
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Les modules de bureau optionnels n'ont pas pu etre installes. Luma fonctionnera quand meme dans sa fenetre."
}

New-Item -ItemType Directory -Path (Join-Path $Root "data") -Force | Out-Null

if (-not $NoShortcut) {
    try {
        $Desktop = [Environment]::GetFolderPath("Desktop")
        $ShortcutPath = Join-Path $Desktop "Luma.lnk"
        $Shell = New-Object -ComObject WScript.Shell
        $Shortcut = $Shell.CreateShortcut($ShortcutPath)
        $Shortcut.TargetPath = $VenvPythonw
        $Shortcut.Arguments = '"' + (Join-Path $Root "run_gui.py") + '"'
        $Shortcut.WorkingDirectory = $Root
        $Shortcut.Description = "Luma — compagnon IA persistant local"
        $Icon = Join-Path $Root "assets\luma.ico"
        if (Test-Path $Icon) { $Shortcut.IconLocation = $Icon }
        $Shortcut.Save()
        Write-Host "Raccourci Luma cree sur le Bureau." -ForegroundColor Green
    } catch {
        Write-Warning "Le raccourci Bureau n'a pas pu etre cree. Utilise start_luma.bat."
    }
}

Write-Host "Verification locale..."
& $VenvPython diagnose_luma.py
if ($LASTEXITCODE -ne 0) { throw "Le diagnostic local a echoue." }

if (-not $SkipSetup) {
    Write-Host "Ouverture de la configuration..."
    & $VenvPython setup_luma.py
    if ($LASTEXITCODE -ne 0) { throw "La configuration n'a pas pu demarrer." }
}

Write-Host ""
Write-Host "Installation terminee." -ForegroundColor Green
Write-Host "Le raccourci Bureau et start_luma.bat permettent de relancer Luma."

if (-not $NoLaunch) {
    Write-Host "Lancement de Luma..."
    Start-Process -FilePath $VenvPythonw -ArgumentList ('"' + (Join-Path $Root "run_gui.py") + '"') -WorkingDirectory $Root
}
