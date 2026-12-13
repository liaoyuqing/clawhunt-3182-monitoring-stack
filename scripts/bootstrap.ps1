#Requires -Version 5.1
# Generate local development credentials from the KMS/credential-service names.
# Production replaces this step with a call to the credential service; the
# resulting files are mounted into containers as Docker secrets.
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$SecretDir = Join-Path $Root 'secrets'
New-Item -ItemType Directory -Force $SecretDir | Out-Null

function New-Secret {
    param([int]$Length = 32)
    $alphabet = 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] $Length
    $rng.GetBytes($bytes)
    -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
}

$secrets = [ordered]@{
    'grafana_admin_password' = 'clawhunt/monitoring/grafana-admin'
    'pg_superuser_password'  = 'clawhunt/monitoring/pg-superuser'
    'pg_monitor_password'    = 'clawhunt/monitoring/pg-monitor'
    'pg_replication_password' = 'clawhunt/monitoring/pg-replication'
}

$sources = @()
$created = @()
foreach ($name in $secrets.Keys) {
    $path = Join-Path $SecretDir $name
    if (-not (Test-Path $path) -or (Get-Item $path).Length -eq 0) {
        Set-Content -Path $path -Value (New-Secret) -NoNewline -Encoding ascii
        $created += $name
    }
    $sources += ('{0} <- {1}' -f $path, $secrets[$name])
}
Set-Content -Path (Join-Path $SecretDir 'secret-sources.txt') -Value $sources -Encoding utf8

$envFile = Join-Path $Root '.env'
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $Root '.env.example') $envFile
}

Write-Output ('secrets ready: ' + ($secrets.Keys -join ', '))
Write-Output ('generated now: ' + (($created | ForEach-Object { $_ }) -join ', '))
Write-Output 'values are local development credentials; they are git-ignored'
