# One-shot launcher for assessment demo (Windows)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}
& .\.venv\Scripts\Activate.ps1
pip install -q -e ".[dev]"
python scripts/generate_pdfs.py
# Clear broken index from failed ingest, then rebuild
if (Test-Path "storage\chroma") { Remove-Item -Recurse -Force "storage\chroma" }
python scripts/ingest.py
if ($LASTEXITCODE -ne 0) { Write-Host "Ingest failed — fix errors above." -ForegroundColor Red; exit 1 }
Write-Host "`nStarting server at http://localhost:8080`n" -ForegroundColor Green
$env:PYTHONPATH = "$PSScriptRoot\src"
Set-Location $PSScriptRoot
uvicorn api.main:app --host 0.0.0.0 --port 8080
