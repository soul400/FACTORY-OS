param(
    [string]$PgBin = "C:\Program Files\PostgreSQL\18\bin",
    [string]$PgUser = "postgres",
    [string]$DbName = "factory_os"
)

$ErrorActionPreference = "Stop"
$psql = Join-Path $PgBin "psql.exe"

Write-Host "Checking PostgreSQL readiness..."
& (Join-Path $PgBin "pg_isready.exe") -h localhost -p 5432

Write-Host "Creating database '$DbName' if it does not exist..."
$exists = & $psql -h localhost -p 5432 -U $PgUser -tAc "SELECT 1 FROM pg_database WHERE datname='$DbName'"
if ($exists -ne "1") {
    & $psql -h localhost -p 5432 -U $PgUser -c "CREATE DATABASE $DbName;"
    Write-Host "Database '$DbName' created."
} else {
    Write-Host "Database '$DbName' already exists."
}

Write-Host "Running Alembic migrations..."
.\.venv\Scripts\alembic.exe upgrade head
Write-Host "Done."
