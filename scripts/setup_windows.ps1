$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$service = Join-Path $projectRoot 'microservice'
$venv = Join-Path $service '.venv'
$python = Join-Path $venv 'Scripts\python.exe'

Get-Command node.exe, npm.cmd, python.exe -ErrorAction Stop | Out-Null
if (!(Test-Path -LiteralPath $python)) {
    & python.exe -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python virtual environment.' }
}

& $python -m pip install -r (Join-Path $service 'requirements.txt') -r (Join-Path $projectRoot 'requirements-dev.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not install Python dependencies.' }

$envFile = Join-Path $service '.env'
if (!(Test-Path -LiteralPath $envFile)) {
    Copy-Item -LiteralPath (Join-Path $service '.env.example') -Destination $envFile
}

if (!(Get-Command n8n.cmd -ErrorAction SilentlyContinue)) {
    & npm.cmd install --global n8n@2.48.7
    if ($LASTEXITCODE -ne 0) { throw 'Could not install n8n.' }
}
