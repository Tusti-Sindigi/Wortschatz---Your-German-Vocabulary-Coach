# One-click Windows 10/11 setup for Wortschatz
# Creates .venv, installs all dependencies, creates Desktop shortcut, and launches the app.
$ErrorActionPreference = "Stop"

$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $AppDir

Write-Host ""
Write-Host "=== Wortschatz Setup (Windows 10/11) ===" -ForegroundColor Yellow
Write-Host ""

# 1. Verify Python 3.11+ is available
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) {
    Write-Host "Python was not found on your system." -ForegroundColor Red
    Write-Host "Please install Python 3.11 or newer from https://www.python.org/downloads/ (check 'Add Python to PATH') and run install.bat again."
    exit 1
}

$pyVersion = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$major, $minor = $pyVersion.Split('.')
if ([int]$major -lt 3 -or ([int]$major -eq 3 -and [int]$minor -lt 11)) {
    Write-Host "Python $pyVersion found, but Wortschatz requires Python 3.11 or newer." -ForegroundColor Red
    exit 1
}
Write-Host "[1/4] Found Python $pyVersion" -ForegroundColor Green

# 2. Create virtual environment
$venvDir = Join-Path $AppDir ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
$venvPythonW = Join-Path $venvDir "Scripts\pythonw.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "[2/4] Creating virtual environment (.venv)..."
    & python -m venv $venvDir
} else {
    Write-Host "[2/4] Virtual environment (.venv) already exists." -ForegroundColor Green
}

# 3. Install dependencies
Write-Host "[3/4] Installing dependencies (this may take a minute on first run)..."
& $venvPython -m pip install --upgrade pip --quiet
& $venvPython -m pip install -r (Join-Path $AppDir "requirements.txt") --quiet

# 4. Create Desktop shortcut pointing to signed pythonw.exe (Smart App Control friendly)
$ws = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "Wortschatz.lnk"
$s = $ws.CreateShortcut($shortcutPath)
$s.TargetPath = $venvPythonW
$s.Arguments = '"' + (Join-Path $AppDir "main.py") + '"'
$s.WorkingDirectory = $AppDir
$s.IconLocation = Join-Path $AppDir "assets\wortschatz.ico"
$s.Description = "Wortschatz — German Vocabulary Coach"
$s.Save()
Write-Host "[4/4] Created Desktop shortcut: $shortcutPath" -ForegroundColor Green

Write-Host ""
Write-Host "Setup complete! Launching Wortschatz..." -ForegroundColor Yellow
Start-Process -FilePath $venvPythonW -ArgumentList ('"' + (Join-Path $AppDir "main.py") + '"') -WorkingDirectory $AppDir
