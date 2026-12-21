param(
    [string]$ContainerName = "cloudforge-postgres-1",
    [string]$Database = "cloudforge",
    [string]$User = "cloudforge",
    [string]$BackupDir = "$PSScriptRoot\..\backups",
    [int]$RetainCount = 7
)

New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$outFile = Join-Path $BackupDir "cloudforge_${timestamp}.sql"

docker exec $ContainerName pg_dump -U $User -d $Database --clean --if-exists | Out-File -FilePath $outFile -Encoding utf8
if ($LASTEXITCODE -ne 0) {
    Write-Error "Falha ao executar pg_dump no container $ContainerName"
    exit 1
}

Get-ChildItem -Path $BackupDir -Filter "cloudforge_*.sql" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $RetainCount |
    Remove-Item -Force

Write-Output "Backup concluído: $outFile"
