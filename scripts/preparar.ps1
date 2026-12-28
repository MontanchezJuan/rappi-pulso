# Crea el entorno virtual con Python 3.13, instala dependencias y compila el frontend.
# Uso: powershell -ExecutionPolicy Bypass -File scripts\preparar.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Invoke-Step([string]$Name, [scriptblock]$Action) {
    Write-Host "`n== $Name" -ForegroundColor Cyan
    $global:LASTEXITCODE = 0
    & $Action
    if ($LASTEXITCODE -ne 0) { throw "Fallo el paso: $Name" }
}

if (-not (Test-Path ".venv")) {
    Invoke-Step "Crear .venv con Python 3.13" { py -3.13 -m venv .venv }
}
$python = ".\.venv\Scripts\python.exe"
Invoke-Step "Comprobar la version de Python" {
    & $python -c "import sys; print(sys.version); sys.exit(sys.version_info[:2] != (3, 13))"
}
Invoke-Step "Instalar paquetes de Python" { & $python -m pip install -r backend\requirements-dev.txt }
Invoke-Step "Instalar paquetes del frontend" { npm.cmd --prefix frontend ci }
Invoke-Step "Compilar el frontend" { npm.cmd --prefix frontend run build }

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "`nSe creo .env. Abrelo y escribe tu GEMINI_API_KEY." -ForegroundColor Yellow
}
Write-Host "`nListo. Ahora ejecuta scripts\verificar.ps1 y luego scripts\iniciar.ps1" -ForegroundColor Green
