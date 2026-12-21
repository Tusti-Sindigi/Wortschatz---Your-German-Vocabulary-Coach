# Build Wortschatz desktop executable (one-folder, windowed) into dist\Wortschatz\
# and package release\Wortschatz-v1.0.0-windows.zip
param(
    [string]$Version = "v1.0.0"
)
$ErrorActionPreference = "Stop"

.venv\Scripts\python.exe -m PyInstaller `
    --noconfirm `
    --onedir `
    --windowed `
    --name Wortschatz `
    --icon assets\wortschatz.ico `
    --version-file version_info.txt `
    --add-data "assets;assets" `
    --hidden-import keyring.backends.Windows `
    --hidden-import edge_tts `
    --collect-data tzdata `
    main.py

New-Item -ItemType Directory -Force -Path release | Out-Null
$zipPath = "release\Wortschatz-$Version-windows.zip"
Compress-Archive -Path "dist\Wortschatz\*" -DestinationPath $zipPath -Force
Write-Host "Built and packaged: $zipPath" -ForegroundColor Green
