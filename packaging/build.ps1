# Builds dist\AllSpeakers. Add the installer with Inno Setup: iscc /DVersion=1.0.0 packaging\installer.iss
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
py -m PyInstaller --noconfirm --clean --windowed --name AllSpeakers --icon "$PWD\all_speakers\icon.ico" `
    --add-data "$PWD\all_speakers\icon.ico;all_speakers" --collect-data soundcard --specpath build `
    --add-data "$PWD\LICENSE;." --paths . all_speakers\__main__.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
