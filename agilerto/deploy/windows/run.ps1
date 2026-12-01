<#
Start Agilerto for real use (one server for the app and the API, reachable from phones on the same WiFi).

    powershell -ExecutionPolicy Bypass -File deploy\windows\run.ps1
    powershell -ExecutionPolicy Bypass -File deploy\windows\run.ps1 -Port 8080 -LocalOnly

Settings come from environment variables, for example  $env:OLLAMA_MODEL = 'qwen2.5:3b'  before running.
Press Ctrl+C to stop.
#>
param(
    [int]$Port = 0,
    [switch]$LocalOnly
)
$ErrorActionPreference = 'Stop'

$Root    = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Backend = Join-Path $Root 'backend'
$VenvPy  = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPy)) { throw 'Not installed yet. Run deploy\windows\install.ps1 first.' }

if ($Port -eq 0) {
    $portFile = Join-Path $PSScriptRoot 'port.txt'
    $Port = if (Test-Path $portFile) { [int](Get-Content $portFile -TotalCount 1) } else { 8000 }
}
$bind = if ($LocalOnly) { '127.0.0.1' } else { '0.0.0.0' }

Set-Location $Backend
# One worker only (the refresh scheduler and rate limiter live in the process).
# --no-access-log keeps GPS coordinates, which travel in the URL, out of the console and logs.
& $VenvPy -m uvicorn app.main:app --host $bind --port $Port --workers 1 --no-access-log
