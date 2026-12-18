[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$DataDirectory,
    [ValidateSet('check', 'preview', 'run')][string]$Mode = 'check',
    [ValidateRange(1,65535)][int]$Port = 8020,
    [switch]$Web
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Create .venv and install requirements.txt first.'
}
$data = (Resolve-Path -LiteralPath $DataDirectory).ProviderPath
$arguments = @('-X', 'utf8', (Join-Path $root 'geo_server.py'), $Mode, '--home', $data, '--port', $Port)
if ($Web) { $arguments += '--web' }
& $python @arguments
exit $LASTEXITCODE
