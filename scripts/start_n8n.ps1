$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$logPath = Join-Path $projectRoot 'linkedin_run_log.csv'

if (!(Test-Path -LiteralPath $logPath)) {
    Set-Content -LiteralPath $logPath -Encoding ascii -Value 'timestamp,route,status,confidence,min_confidence,dry_run,model,draft'
}

$previousFileAccess = $env:N8N_RESTRICT_FILE_ACCESS_TO
$previousListenAddress = $env:N8N_LISTEN_ADDRESS
Push-Location -LiteralPath $projectRoot
try {
    $env:N8N_RESTRICT_FILE_ACCESS_TO = $projectRoot
    $env:N8N_LISTEN_ADDRESS = '127.0.0.1'
    & n8n.cmd start
    if ($LASTEXITCODE -ne 0) { throw 'n8n exited with an error.' }
} finally {
    $env:N8N_RESTRICT_FILE_ACCESS_TO = $previousFileAccess
    $env:N8N_LISTEN_ADDRESS = $previousListenAddress
    Pop-Location
}
