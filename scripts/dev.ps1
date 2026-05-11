# Startet Backend (Port 8765) und Frontend (Port 5173) parallel in neuen PowerShell-Fenstern.
# Nutzung: .\scripts\dev.ps1

$root = Split-Path -Parent $PSScriptRoot

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root'; .\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --port 8765"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev"

Write-Host "Backend:  http://127.0.0.1:8765/api/health"
Write-Host "Frontend: http://localhost:5173"
