# Recompile l'executable Windows autonome dans dist\MesCoursASRBD.exe
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".\.venv\Scripts\flet.exe")) {
    throw "Environnement virtuel .venv introuvable. Creez-le avec : python -m venv .venv && .\.venv\Scripts\pip install -r requirements.txt pyinstaller"
}

.\.venv\Scripts\flet.exe pack main.py `
    --yes `
    --name "MesCoursASRBD" `
    --icon "assets\app.ico" `
    --add-data "assets;assets" `
    --product-name "Mes cours - Bac+3 ASRBD" `
    --file-description "Gestionnaire de cours Bac+3 ASRBD" `
    --product-version "2.0.0.0" `
    --file-version "2.0.0.0"
