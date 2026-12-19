# Build Wortschatz desktop executable (one-folder, windowed) into dist\Wortschatz\
$ErrorActionPreference = "Stop"

.venv\Scripts\python.exe -m PyInstaller `
    --noconfirm `
    --onedir `
    --windowed `
    --name Wortschatz `
    --icon assets\wortschatz.ico `
    --add-data "assets;assets" `
    --hidden-import keyring.backends.Windows `
    main.py
