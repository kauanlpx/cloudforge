$ErrorActionPreference = "Stop"
$root = Resolve-Path "$PSScriptRoot\.."

Write-Output "=== 1. Validando docker-compose.yml ==="
Push-Location $root
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw "docker-compose.yml inválido" }

Write-Output "=== 2. Backend Ruff, Bandit e Pytest ==="
Push-Location "$root\backend"
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\bandit.exe -r app -ll
.\.venv\Scripts\python.exe -m pytest -v
Pop-Location

Write-Output "=== 3. Frontend Vitest e Build ==="
Push-Location "$root\frontend"
npm.cmd test
npm.cmd run build
Pop-Location
Pop-Location

Write-Output "=== CloudForge validado com sucesso ==="
