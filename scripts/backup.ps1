# Daily SQLite backup for Windows.
#   PowerShell> .\scripts\backup.ps1

$ProjectDir = Split-Path -Parent $PSScriptRoot
$DbFile = Join-Path $ProjectDir "instance\bonus_tracker.db"
$BackupDir = Join-Path $ProjectDir "backups"
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir | Out-Null
}

if (-not (Test-Path $DbFile)) {
    Write-Host "Database not found at $DbFile — nothing to back up."
    exit 0
}

$BackupFile = Join-Path $BackupDir "bonus_tracker_$Timestamp.db"
Copy-Item $DbFile $BackupFile

Write-Host "Backed up to: $BackupFile"

# Keep last 30 backups
Get-ChildItem $BackupDir -Filter "bonus_tracker_*.db" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip 30 |
    Remove-Item
