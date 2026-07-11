# Stop and remove the FinAlly container (Windows PowerShell). Idempotent.
# The db/ directory is left untouched so data persists.
$ErrorActionPreference = "Stop"

$Container = "finally"

docker container inspect $Container *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Host "Stopping and removing '$Container'..."
    docker rm -f $Container | Out-Null
    Write-Host "Stopped."
} else {
    Write-Host "Container '$Container' is not running."
}
