# Estilo, pruebas y compilacion de produccion. Ejecutar antes de entregar.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Push-Location "$root\backend"
try {
    & "$root\.venv\Scripts\python.exe" -m ruff check .
    if ($LASTEXITCODE -ne 0) { throw "Hay errores de estilo" }
    & "$root\.venv\Scripts\python.exe" -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Hay pruebas fallidas" }
} finally { Pop-Location }
npm.cmd --prefix "$root\frontend" run build
if ($LASTEXITCODE -ne 0) { throw "No compila el frontend" }
Write-Host "`nTodo en orden" -ForegroundColor Green
