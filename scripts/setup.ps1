<#
One-step setup for Argus on Windows.

Creates a virtual environment in .venv (inside the project folder), installs the pinned
dependencies from requirements-dev.txt and installs Argus itself in editable mode.
Run it again any time; it reuses the existing .venv.

Usage (from the project folder, in PowerShell):
    powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
    powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Runtime   # skip test/packaging tools
Then start the app:
    .\.venv\Scripts\python.exe main.py
#>
param(
    [switch]$Runtime,        # install only what the app needs (requirements.txt)
    [string]$Python = ""     # path to a specific python.exe (3.11 or newer)
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Test-Python([string[]]$cmd) {
    try {
        $exe = $cmd[0]
        $rest = @()
        if ($cmd.Length -gt 1) { $rest = $cmd[1..($cmd.Length - 1)] }
        $v = & $exe @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $v) { return $false }
        $parts = $v.Trim().Split(".")
        return ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 11)
    } catch { return $false }
}

# PySide6 installs files with very long paths (about 175 characters below .venv). Without Windows long path
# support, a project folder whose path is longer than about 80 characters makes pip fail half-way.
$longPaths = 0
try { $longPaths = (Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -ErrorAction Stop).LongPathsEnabled } catch { }
if ($root.Length -gt 80 -and $longPaths -ne 1) {
    Write-Error ("The project folder path is $($root.Length) characters long and Windows long path support is off, " +
                 "so installing PySide6 would fail. Move or clone the project to a shorter folder (for example C:\src\argus), " +
                 "or enable long paths: https://pip.pypa.io/warnings/enable-long-paths")
}

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $candidates = @()
    if ($Python) { $candidates += , @($Python) }
    $candidates += , @("py", "-3.12")
    $candidates += , @("py", "-3.11")
    $candidates += , @("python")
    $found = $null
    foreach ($c in $candidates) {
        if (Test-Python $c) { $found = $c; break }
    }
    if (-not $found) {
        Write-Error "Python 3.11 or newer was not found. Install Python 3.12 from https://www.python.org/downloads/windows/ (tick 'Add python.exe to PATH'), then run this script again."
    }
    Write-Host "Creating .venv with: $($found -join ' ')"
    $exe = $found[0]
    $rest = @()
    if ($found.Length -gt 1) { $rest = $found[1..($found.Length - 1)] }
    & $exe @rest -m venv .venv
    if ($LASTEXITCODE -ne 0) { Write-Error "Could not create the virtual environment." }
}

$requirements = if ($Runtime) { "requirements.txt" } else { "requirements-dev.txt" }
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { Write-Error "pip upgrade failed." }
& $venvPython -m pip install -r $requirements
if ($LASTEXITCODE -ne 0) { Write-Error "Installing $requirements failed." }
& $venvPython -m pip install --no-deps -e .
if ($LASTEXITCODE -ne 0) { Write-Error "Installing Argus failed." }
# The 3D views need Qt Quick 3D, which comes with PySide6-Addons (not with PySide6-Essentials alone)
& $venvPython -c "import PySide6.QtQuick3D, PySide6.QtQuick"
if ($LASTEXITCODE -ne 0) { Write-Error "PySide6 is installed without Qt Quick 3D (PySide6-Addons). Run this script again, or: .venv\Scripts\python.exe -m pip install -r requirements.txt" }

Write-Host ""
Write-Host "Done. Start Argus with:"
Write-Host "    .\.venv\Scripts\python.exe main.py"
if (-not $Runtime) {
    Write-Host "Run the tests with:"
    Write-Host "    .\.venv\Scripts\python.exe -m pytest"
}
