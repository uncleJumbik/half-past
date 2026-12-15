param(
    [switch]$OneFile,
    [string]$Python
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not $Python) {
        $Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $Python)) {
            python -m venv .venv
            if ($LASTEXITCODE) { throw 'Could not create the build environment.' }
        }
    }

    $output = if ($OneFile) { 'dist\HalfPast.exe' } else { 'dist\HalfPast\HalfPast.exe' }
    foreach ($db in 'dist\HalfPast\data\time_tracker.db', 'dist\HalfPast\_internal\data\time_tracker.db') {
        if (-not $OneFile -and (Test-Path -LiteralPath $db)) {
            throw "Back up and relocate $db before rebuilding the application folder."
        }
    }

    & $Python -m pip install -r requirements-dev.txt
    if ($LASTEXITCODE) { throw 'Could not install PyInstaller.' }
    $options = @('--clean', '--noconfirm', '--windowed', '--name', 'HalfPast', '--icon', 'half-past.ico')
    if ($OneFile) { $options += '--onefile' }
    & $Python -m PyInstaller @options main.py
    if ($LASTEXITCODE -or -not (Test-Path -LiteralPath $output)) {
        throw 'Half Past build failed.'
    }
    $check = Start-Process -FilePath $output -ArgumentList '--check' -WindowStyle Hidden -PassThru -Wait
    if ($check.ExitCode -ne 0) { throw "Startup check failed with exit code $($check.ExitCode)." }
    Write-Host "Built and checked $output"
} finally {
    Pop-Location
}
