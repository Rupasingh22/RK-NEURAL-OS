# Safe PostgreSQL restore script for RK-NEURAL OS (Windows PowerShell)
# IMPORTANT: Always test restores against a SEPARATE database first!
# Usage: .\scripts\restore_db.ps1 -BackupFile "D:\new-project\RK-NEURAL-OS\backups\file.dump" -TargetDb "rk_neural_os_restore_test"
param(
    [Parameter(Mandatory = $true)][string]$BackupFile,
    [Parameter(Mandatory = $true)][string]$TargetDb,
    [string]$DbHost = "127.0.0.1",
    [int]$DbPort = 5432,
    [string]$DbUser = "rk_neural"
)

$ErrorActionPreference = "Stop"
$pgRestore = "C:\Program Files\PostgreSQL\16\bin\pg_restore.exe"
if (-not (Test-Path $pgRestore)) {
    throw "pg_restore.exe not found at $pgRestore"
}
if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}
if ($TargetDb -eq "rk_neural_os") {
    throw "Safety guard: refusing to restore directly over primary database 'rk_neural_os'. Restore to a new/test database first."
}

Write-Host "Restoring '$BackupFile' into '$TargetDb'..."
& $pgRestore -h $DbHost -p $DbPort -U $DbUser -d $TargetDb --clean --if-exists $BackupFile
if ($LASTEXITCODE -ne 0) {
    throw "pg_restore failed with exit code $LASTEXITCODE"
}
Write-Host "Restore completed into '$TargetDb'."
