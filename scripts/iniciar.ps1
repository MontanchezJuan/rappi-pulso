# Inicia la aplicacion en http://127.0.0.1:8000 (Ctrl+C para detener).
$root = Split-Path $PSScriptRoot -Parent
Set-Location "$root\backend"
Write-Host "Abre http://127.0.0.1:8000" -ForegroundColor Green
& "$root\.venv\Scripts\python.exe" -m uvicorn app.main:app --port 8000 --reload
