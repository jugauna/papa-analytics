# Levanta la web en esta PC con el commit y la fecha a la vista (barra de sesión, /api/version).
# Uso, en la raíz del repo: powershell -ExecutionPolicy Bypass -File scripts\local-up.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$commit = (git rev-parse --short HEAD).Trim()
git diff --quiet HEAD
if ($LASTEXITCODE -ne 0) { $commit = "$commit+cambios" }
$env:GIT_COMMIT = $commit
$env:BUILD_DATE = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mmZ")

docker compose up -d --build
docker compose ps
