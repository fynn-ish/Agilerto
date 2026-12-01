$ErrorActionPreference = 'Stop'

$backend = Join-Path $PSScriptRoot 'agilerto/backend'
$frontend = Join-Path $PSScriptRoot 'agilerto/frontend'
$shell = (Get-Process -Id $PID).Path

$backendCommand = @'
$Host.UI.RawUI.WindowTitle = 'Agilerto FastAPI - port 8000'
$venvPython = Join-Path (Get-Location) '.venv/Scripts/python.exe'
if (Test-Path -LiteralPath $venvPython -PathType Leaf) {
    & $venvPython -m uvicorn app.main:app --host 127.0.0.1 --port 8000
} elseif (Get-Command python.exe -ErrorAction SilentlyContinue) {
    & python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
} else {
    & py.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
}
'@

$frontendCommand = @'
$Host.UI.RawUI.WindowTitle = 'Agilerto Vite - port 5173'
& npm.cmd run dev -- --host localhost --port 5173 --strictPort
'@

foreach ($service in @(
    @{ Directory = $backend; Command = $backendCommand }
    @{ Directory = $frontend; Command = $frontendCommand }
)) {
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($service.Command))
    Start-Process -FilePath $shell -WorkingDirectory $service.Directory -WindowStyle Normal `
        -ArgumentList '-NoExit', '-EncodedCommand', $encoded
}
