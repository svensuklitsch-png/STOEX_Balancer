@echo off
REM Startet Backend (Port 8765) + Frontend (Port 5173) jeweils in eigenem Fenster
REM und oeffnet die App im Standard-Browser.

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [FEHLER] .venv nicht gefunden. Erst einrichten:
    echo     py -3.9 -m venv .venv
    echo     .venv\Scripts\python.exe -m pip install -e ".[dev]"
    pause
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo [FEHLER] frontend\node_modules nicht gefunden. Erst einrichten:
    echo     cd frontend ^&^& npm install
    pause
    exit /b 1
)

start "stoex backend"  cmd /k ".venv\Scripts\python.exe -m uvicorn backend.app:app --reload --port 8765"
start "stoex frontend" cmd /k "cd frontend && npm run dev"

echo Warte auf Server-Start...
timeout /t 4 /nobreak >nul

start "" http://localhost:5173/

echo.
echo Backend:  http://127.0.0.1:8765/api/health
echo Frontend: http://localhost:5173
echo.
echo Zum Stoppen: die beiden Server-Fenster schliessen (oder Strg+C).
