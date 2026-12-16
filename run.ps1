# CloudReaper POC: one command. Builds the dashboard if needed, then serves
# everything on http://localhost:8000
#   .\run.ps1            start
#   .\run.ps1 -Rebuild   rebuild the dashboard first
#   .\run.ps1 -Test      run the backend tests
param([switch]$Rebuild, [switch]$Test)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$py = Join-Path $root "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "Creating Python environment..."
    python -m venv (Join-Path $root "backend\.venv")
    & $py -m pip install -q -r (Join-Path $root "backend\requirements.txt")
}
if (-not (Test-Path (Join-Path $root ".env"))) {
    Copy-Item (Join-Path $root ".env.example") (Join-Path $root ".env")
    Write-Host "Created .env from .env.example. Add your keys there."
}
Push-Location (Join-Path $root "backend")
try {
    if ($Test) { & $py -m pytest; exit $LASTEXITCODE }
    $dist = Join-Path $root "frontend\dist\index.html"
    if ($Rebuild -or -not (Test-Path $dist)) {
        Push-Location (Join-Path $root "frontend")
        if (-not (Test-Path "node_modules")) { npm install }
        npm run build
        Pop-Location
    }
    Write-Host "CloudReaper on http://localhost:8000"
    & $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
} finally { Pop-Location }
