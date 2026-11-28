<#
  Media Renamer - Windows installer / updater.

  Safe to re-run at any time. It:
    1. copies the app code to %LOCALAPPDATA%\MediaRenamer (replacing the old copy)
    2. creates a Python venv there and installs requirements (only when they change)
    3. downloads libmpv-2.dll the first time (shinchiro/mpv-winbuild-cmake)
    4. creates "Media Renamer" shortcuts on the Desktop and in the Start menu
#>
param([switch]$NoShortcuts)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest is very slow with the progress bar
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$Src  = Split-Path -Parent $PSScriptRoot
$App  = Join-Path $env:LOCALAPPDATA 'MediaRenamer'
$Venv = Join-Path $App '.venv'
$Py   = Join-Path $Venv 'Scripts\python.exe'
$Pyw  = Join-Path $Venv 'Scripts\pythonw.exe'
$Dll  = Join-Path $App 'libmpv-2.dll'

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

function Find-Python {
    # Prefer the py launcher, then python on PATH. Skips the Microsoft Store stub.
    $candidates = @(@('py', '-3'), @('python'))
    foreach ($c in $candidates) {
        $exe = $c[0]; $pre = @($c | Select-Object -Skip 1)
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        try {
            $out = & $exe @pre -c "import sys; print(sys.version_info >= (3, 10)); print(sys.executable)" 2>$null
        } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $out -and $out[0] -eq 'True') { return $out[1] }
    }
    throw "Python 3.10+ not found. Install it from https://www.python.org/downloads/ and re-run."
}

New-Item -ItemType Directory -Force -Path $App | Out-Null

# 1. App code ---------------------------------------------------------------
Step "Copying app to $App"
robocopy (Join-Path $Src 'renamer') (Join-Path $App 'renamer') /MIR /XD __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Copying the app failed (robocopy exit code $LASTEXITCODE)." }
Copy-Item (Join-Path $Src 'requirements.txt') $App -Force

# 2. Python venv + packages ---------------------------------------------------
if (-not (Test-Path $Py)) {
    $base = Find-Python
    Step "Creating Python environment with $base"
    & $base -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Creating the venv failed." }
}
$reqFile  = Join-Path $App 'requirements.txt'
$hashFile = Join-Path $App '.requirements.sha256'
$reqHash  = (Get-FileHash $reqFile -Algorithm SHA256).Hash
$oldHash  = if (Test-Path $hashFile) { Get-Content $hashFile -Raw } else { '' }
if ($reqHash -ne $oldHash.Trim()) {
    Step "Installing Python packages (PySide6 is large, this can take a few minutes)"
    & $Py -m pip install --disable-pip-version-check -q -r $reqFile
    if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
    Set-Content -Path $hashFile -Value $reqHash
} else {
    Step "Python packages up to date"
}

# 3. libmpv -------------------------------------------------------------------
if (-not (Test-Path $Dll)) {
    Step "Downloading libmpv (mpv-dev-x86_64 from shinchiro/mpv-winbuild-cmake)"
    $rel = Invoke-RestMethod 'https://api.github.com/repos/shinchiro/mpv-winbuild-cmake/releases/latest' `
        -Headers @{ 'User-Agent' = 'MediaRenamer-installer' }
    $asset = $rel.assets | Where-Object { $_.name -match '^mpv-dev-x86_64-\d' } | Select-Object -First 1
    if (-not $asset) { throw "No mpv-dev-x86_64 archive in the latest release." }
    $tmp = Join-Path $env:TEMP $asset.name
    Invoke-WebRequest $asset.browser_download_url -OutFile $tmp -UseBasicParsing
    tar.exe -xf $tmp -C $App libmpv-2.dll
    Remove-Item $tmp -Force
    if (-not (Test-Path $Dll)) { throw "libmpv-2.dll was not found in $($asset.name)." }
    Write-Host "    $($asset.name)"
} else {
    Step "libmpv already present"
}

# 4. Shortcuts ----------------------------------------------------------------
if (-not $NoShortcuts) {
    $shell = New-Object -ComObject WScript.Shell
    $dirs = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
    foreach ($dir in $dirs) {
        $path = Join-Path $dir 'Media Renamer.lnk'
        Step "Shortcut: $path"
        $lnk = $shell.CreateShortcut($path)
        $lnk.TargetPath       = $Pyw
        $lnk.Arguments        = '-m renamer'
        $lnk.WorkingDirectory = $App
        $lnk.IconLocation     = (Join-Path $App 'renamer\assets\icon.ico') + ',0'
        $lnk.Description      = 'Keyboard-driven video and GIF renamer'
        $lnk.Save()
    }
}

Write-Host ""
Write-Host "Media Renamer is installed. Double-click 'Media Renamer' on your Desktop or in the Start menu," -ForegroundColor Green
Write-Host "or drop a folder onto the shortcut to open it directly." -ForegroundColor Green
