# Stop and remove the FinAlly container (Windows PowerShell). Idempotent.
# The db/ directory is left untouched so data persists.
$ErrorActionPreference = "Continue"

$Container = "finally"

# `docker ps -aq -f name=^finally$` returns empty (no error) when none exists,
# avoiding the PowerShell 5.1 native-stderr-as-error trap that `inspect` triggers.
$existing = docker ps -aq -f "name=^$Container$"
if ($existing) {
    Write-Host "Stopping and removing '$Container'..."
    docker rm -f $Container | Out-Null
    Write-Host "Stopped."
} else {
    Write-Host "Container '$Container' is not running."
}
