# Instala dependencias, baixa os modelos e compila a interface (Windows).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
function Check { if ($LASTEXITCODE -ne 0) { throw "Falhou (codigo $LASTEXITCODE)" } }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "Instale o uv: https://docs.astral.sh/uv/" }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "Instale o Node.js 22 ou mais novo" }

$extras = @()
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { $extras = @("--extra", "cuda") }
uv sync @extras; Check
uv run --no-sync python scripts/download_models.py @args; Check
Push-Location frontend
npm ci; Check
npm run build; Check
Pop-Location
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Write-Host "Pronto. Edite o .env e rode: scripts\run.ps1"
