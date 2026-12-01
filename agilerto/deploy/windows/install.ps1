<#
Agilerto installer for a Windows laptop or mini-PC. Run from PowerShell, from the release folder or the project folder:

    powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1
    powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1 -Firewall -Autostart   # run as Administrator

  -Firewall    allow phones on the same (private) WiFi to connect on the port
  -Autostart   start Agilerto when this Windows user logs in
  -Port 8000   change the port
  -SkipRefresh do not fetch weather/news now

Safe to run again (it also works as the updater). Ollama is installed separately from https://ollama.com/download.
#>
param(
    [switch]$Firewall,
    [switch]$Autostart,
    [switch]$SkipRefresh,
    [int]$Port = 8000
)
$ErrorActionPreference = 'Stop'

function Say($m)  { Write-Host "==> $m" -ForegroundColor Cyan }
function Warn($m) { Write-Host "WARN: $m" -ForegroundColor Yellow }

$Root    = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path     # folder with backend\, frontend\, deploy\
$Backend = Join-Path $Root 'backend'
if (-not (Test-Path (Join-Path $Backend 'app'))) { throw "Cannot find backend\app. Run this from a release folder or the project folder." }

# ---- Python 3.11+
Say 'Checking Python'
$py = $null
foreach ($cand in @(@('py', '-3'), @('python'))) {
    $exe = Get-Command $cand[0] -ErrorAction SilentlyContinue
    if (-not $exe) { continue }
    $args2 = @($cand | Select-Object -Skip 1) + @('-c', 'import sys; print(1 if sys.version_info >= (3,11) else 0)')
    $ok = & $cand[0] @args2 2>$null
    if ($ok -eq '1') { $py = $cand; break }
}
if (-not $py) { throw 'Python 3.11 or newer is required. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".' }
$pyArgs = @($py | Select-Object -Skip 1)

# ---- virtual environment and packages
$Venv = Join-Path $Backend '.venv'
$VenvPy = Join-Path $Venv 'Scripts\python.exe'
if (-not (Test-Path $VenvPy)) {
    Say 'Creating the Python environment'
    & $py[0] @pyArgs -m venv $Venv
}
Say 'Installing Python packages'
$lock = Join-Path $Backend 'requirements.lock.txt'
$req  = Join-Path $Backend 'requirements.txt'
if (-not (Test-Path $lock)) { $lock = $req }
$wheels = Join-Path $Root 'wheels'
if (Test-Path (Join-Path $wheels '*.whl')) {
    & $VenvPy -m pip install --disable-pip-version-check -q --no-index --find-links $wheels -r $lock
    if ($LASTEXITCODE -ne 0) { throw 'The bundled wheels do not fit this computer. Rebuild the release with --wheels on a matching computer.' }
} else {
    & $VenvPy -m pip install --disable-pip-version-check -q -r $lock
    if ($LASTEXITCODE -ne 0) {
        Warn 'Pinned versions failed; trying requirements.txt'
        & $VenvPy -m pip install --disable-pip-version-check -q -r $req
        if ($LASTEXITCODE -ne 0) { throw 'pip could not install the packages. Is the internet on?' }
    }
}

# ---- frontend build
$Dist = Join-Path $Root 'frontend\dist\index.html'
if (-not (Test-Path $Dist)) {
    if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
        Say 'Building the frontend'
        Push-Location (Join-Path $Root 'frontend')
        try { & npm.cmd ci; if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
              & npm.cmd run build; if ($LASTEXITCODE -ne 0) { throw 'npm run build failed' } }
        finally { Pop-Location }
    } else {
        throw 'No built frontend (frontend\dist). Use a release made by deploy/build_release.sh, or install Node.js 20.19+.'
    }
}

# ---- data
Push-Location $Backend
try {
    Say 'Loading the saved data'
    & $VenvPy seed.py
    if ($LASTEXITCODE -ne 0) { throw 'seed.py failed' }
    if (-not $SkipRefresh) {
        Say 'Fetching weather, earthquakes, advisories, news (needs internet)'
        & $VenvPy refresh.py --force
        if ($LASTEXITCODE -ne 0) { Warn 'Some sources failed. The app still works with saved data.' }
    }
} finally { Pop-Location }

# ---- the launcher
$Launcher = Join-Path $PSScriptRoot 'run.ps1'
Set-Content -Path (Join-Path $PSScriptRoot 'port.txt') -Value $Port -Encoding ascii

if ($Firewall) {
    Say "Opening port $Port on private networks"
    Remove-NetFirewallRule -DisplayName 'Agilerto' -ErrorAction SilentlyContinue
    New-NetFirewallRule -DisplayName 'Agilerto' -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Private | Out-Null
}
if ($Autostart) {
    Say 'Registering the start-at-logon task'
    $action  = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Launcher`""
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $set     = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable
    Register-ScheduledTask -TaskName 'Agilerto' -Action $action -Trigger $trigger -Settings $set -Force | Out-Null
}

Write-Host ''
Say 'Installed. Start it with:'
Write-Host "    powershell -ExecutionPolicy Bypass -File `"$Launcher`""
Write-Host "    then open http://localhost:$Port"
$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' }
foreach ($ip in $ips) { Write-Host "    phones on the same WiFi: http://$($ip.IPAddress):$Port" }
Write-Host ''
Write-Host 'Local AI: install Ollama (https://ollama.com/download), then run:  ollama pull llama3.2:3b'
