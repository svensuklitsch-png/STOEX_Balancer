@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [FEHLER] Python-Umgebung fehlt. Bitte zuerst setup.bat ausfuehren.
    pause
    exit /b 1
)

if not exist "frontend\dist\index.html" (
    echo [INFO] Frontend-Build nicht gefunden, wird jetzt erstellt...
    if not exist "frontend\node_modules" (
        echo [FEHLER] Node-Module fehlen. Bitte zuerst setup.bat ausfuehren.
        pause
        exit /b 1
    )
    cd frontend
    npm run build
    cd /d "%~dp0"
    if errorlevel 1 (
        echo [FEHLER] Frontend-Build fehlgeschlagen.
        pause
        exit /b 1
    )
)

start "stoex_balancer" cmd /k ".venv\Scripts\python.exe -m uvicorn backend.app:app --port 8765 --host 0.0.0.0"

echo Warte auf Server-Start...
timeout /t 3 /nobreak >nul

start "" http://localhost:8765/

echo.
echo stoex_balancer laeuft auf http://localhost:8765
echo Vom Handy (Tailscale): http://%COMPUTERNAME%:8765
echo.
echo Zum Stoppen: das Server-Fenster schliessen.
