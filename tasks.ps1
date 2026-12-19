param(
    [Parameter(Position = 0)]
    [ValidateSet("dev", "down", "test", "test-backend", "test-frontend", "lint", "seed", "eval", "loadtest", "dbrole", "help")]
    [string]$Task = "help"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Step {
    param([string]$Label, [scriptblock]$Command)
    Write-Host "==> $Label" -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "Step failed ($Label), exit code $LASTEXITCODE" }
}

function Test-Backend {
    Invoke-Step "start db and backend" { docker compose up -d db backend }
    Invoke-Step "backend tests" { docker compose exec -T backend pytest -q }
}

function Test-Frontend {
    Invoke-Step "frontend tests" { npm --prefix frontend test }
}

switch ($Task) {
    "dev"           { Invoke-Step "docker compose up" { docker compose up --build } }
    "down"          { Invoke-Step "docker compose down" { docker compose down } }
    "test"          { Test-Backend; Test-Frontend }
    "test-backend"  { Test-Backend }
    "test-frontend" { Test-Frontend }
    "lint" {
        Invoke-Step "ruff check" { docker compose exec -T backend ruff check . }
        Invoke-Step "ruff format" { docker compose exec -T backend ruff format --check . }
        Invoke-Step "typecheck" { npm --prefix frontend run typecheck }
    }
    "seed"     { Invoke-Step "seed" { docker compose exec -T backend python -m scripts.seed } }
    "eval" {
        Invoke-Step "sentiment eval" { docker compose exec -T backend python -m scripts.sentiment_eval }
        Invoke-Step "recommender eval" { docker compose exec -T backend python -m scripts.recsys_eval }
    }
    "loadtest" { Invoke-Step "load test" { docker compose exec -T backend python -m scripts.load_test } }
    "dbrole"   { Invoke-Step "create the application database role" { docker compose exec -T db bash /docker-entrypoint-initdb.d/02-app-role.sh } }
    default {
        Get-Content $PSCommandPath -TotalCount 3 | Select-Object -Skip 1
    }
}
