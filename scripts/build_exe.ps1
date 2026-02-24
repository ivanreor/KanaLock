param(
    [string]$PythonExe = ".\.venv\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"
$ExePath = "dist\KanaLock.exe"
$IconSourcePath = "assets\kanalock_on.ico"
$IconBuildPath = "build\kanalock_app.ico"
$PyInstallerWorkPath = "build\pyinstaller_work"
$VersionModulePath = "src\version.py"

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
                throw "Could not remove $Path after $Attempts attempts. Close KanaLock and try again."
            }
            Start-Sleep -Milliseconds 300
        }
    }
}

function Remove-DirectoryWithRetry {
    param(
        [string]$Path,
        [int]$Attempts = 4
    )

    if (-not (Test-Path $Path)) {
        return
    }

    for ($i = 1; $i -le $Attempts; $i++) {
        try {
            attrib -R "$Path\*" /S /D 2>$null
            Remove-Item -Recurse -Force $Path
            return
        } catch {
            if ($i -eq $Attempts) {
                Write-Warning "Could not fully remove $Path after $Attempts attempts."
                return
            }
            Start-Sleep -Milliseconds 300
        }
    }
}

if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

function Get-BuildVersion {
    try {
        $version = (git describe --tags --dirty --always 2>$null).Trim()
        if (-not [string]::IsNullOrWhiteSpace($version)) {
            return $version
        }
    } catch {
    }

    return "dev"
}

Write-Host "[1/3] Installing runtime and build dependencies..."
& $PythonExe -m pip install --upgrade pip
& $PythonExe -m pip install -r requirements.txt pyinstaller

Write-Host "[2/3] Cleaning old build artifacts..."
if (Test-Path $ExePath) {
    Get-Process KanaLock -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 200
    Remove-FileWithRetry -Path $ExePath
}
Remove-DirectoryWithRetry -Path $PyInstallerWorkPath

if (-not (Test-Path $IconSourcePath)) {
    throw "Icon source not found: $IconSourcePath"
}

Write-Host "[3/5] Generating app version module..."
$BuildVersion = Get-BuildVersion
$EscapedBuildVersion = $BuildVersion.Replace("'", "''")
Set-Content -Path $VersionModulePath -Value "__version__ = '$EscapedBuildVersion'"
Write-Host "Version: $BuildVersion"

Write-Host "[4/5] Preparing application icon..."
& $PythonExe scripts\prepare_app_icon.py --source $IconSourcePath --output $IconBuildPath
if (-not (Test-Path $IconBuildPath)) {
    throw "Prepared icon not found: $IconBuildPath"
}

Write-Host "[5/5] Building KanaLock.exe with PyInstaller..."
& $PythonExe -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name KanaLock `
    --icon $IconBuildPath `
    --workpath $PyInstallerWorkPath `
    --distpath dist `
    --add-data "assets;assets" `
    src\app.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

Remove-DirectoryWithRetry -Path $PyInstallerWorkPath

Write-Host "Done: $ExePath"

