# Start FinAlly in Docker (Windows PowerShell). Idempotent: safe to run repeatedly.
# Pass -Build to force a rebuild of the image.
param([switch]$Build)

# Docker writes progress to stderr; under PowerShell 5.1 that turns into errors
# when ErrorActionPreference is "Stop". Keep going and check exit codes instead.
$ErrorActionPreference = "Continue"

$Image = "finally"
$Container = "finally"
$Port = "8000"

# Resolve the project root (this script lives in scripts/).
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# Build the image if it is missing, or when -Build is passed.
# `docker images -q` prints nothing (and does not error) when the image is absent.
$imageId = docker images -q $Image
if ($Build -or -not $imageId) {
    Write-Host "Building image '$Image'..."
    docker build -t $Image .
    if ($LASTEXITCODE -ne 0) { Write-Error "docker build failed."; exit 1 }
}

# Ensure the bind-mount directory exists.
if (-not (Test-Path "db")) {
    New-Item -ItemType Directory -Path "db" | Out-Null
}

# Replace any existing container so a restart picks up a fresh run.
# `docker ps -aq -f name=^finally$` returns empty (no error) when none exists.
$existing = docker ps -aq -f "name=^$Container$"
if ($existing) {
    Write-Host "Removing existing container '$Container'..."
    docker rm -f $Container | Out-Null
}

# Only pass --env-file when .env exists; Docker errors on a missing file.
$EnvArgs = @()
if (Test-Path ".env") {
    $EnvArgs = @("--env-file", ".env")
}

Write-Host "Starting '$Container'..."
docker run -d --name $Container -p "${Port}:8000" -v "${Root}\db:/app/db" @EnvArgs $Image | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "docker run failed."; exit 1 }

$Url = "http://localhost:$Port"
Write-Host "FinAlly is running at $Url"

# Open the browser as a host-only convenience.
Start-Process $Url
