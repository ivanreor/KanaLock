param(
    [string]$PythonExe = ".\.venv\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"
$ExePath = "dist\KanaLock.exe"

function Remove-FileWithRetry {
    param(
        [string]$Path,
        [int]$Attempts = 4
    )

    if (-not (Test-Path $Path)) {
        return
    }

    for ($i = 1; $i -le $Attempts; $i++) {
        try {
            Remove-Item -Force $Path
            return
        } catch {
            if ($i -eq $Attempts) {
                throw
            }
            Start-Sleep -Milliseconds 300
        }
    }
}

if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

Write-Host "[1/3] Installing runtime and build dependencies..."
& $PythonExe -m pip install --upgrade pip
& $PythonExe -m pip install -r requirements.txt pyinstaller

Write-Host "[2/3] Cleaning old build artifacts..."
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path $ExePath) {
    # If KanaLock is running, Windows can lock the exe and block overwrite.
    Get-Process KanaLock -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 200
    Remove-FileWithRetry -Path $ExePath
}

Write-Host "[3/3] Building KanaLock.exe with PyInstaller..."
& $PythonExe -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name KanaLock `
    --icon assets\kanalock_on.ico `
    --add-data "assets;assets" `
    src\app.py

Write-Host "Done: $ExePath"
