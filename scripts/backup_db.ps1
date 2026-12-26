# Safe PostgreSQL backup script for RK-NEURAL OS (Windows PowerShell)
# Usage: .\scripts\backup_db.ps1 -DbName rk_neural_os -DbUser rk_neural
param(
    [string]$DbHost = "127.0.0.1",
    [int]$DbPort = 5432,
    [string]$DbName = "rk_neural_os",
    [string]$DbUser = "rk_neural",
    [string]$BackupDir = "D:\new-project\RK-NEURAL-OS\backups"
)

$ErrorActionPreference = "Stop"
$pgDump = "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe"
if (-not (Test-Path $pgDump)) {
    throw "pg_dump.exe not found at $pgDump"
}

New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$outFile = Join-Path $BackupDir "${DbName}_${timestamp}.dump"

Write-Host "Backing up '$DbName' to '$outFile' (uses PGPASSWORD env var if set)..."
& $pgDump -h $DbHost -p $DbPort -U $DbUser -F c -f $outFile $DbName
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed with exit code $LASTEXITCODE"
}
Write-Host "Backup completed: $outFile"
