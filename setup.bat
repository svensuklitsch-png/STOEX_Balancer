@echo off
cd /d "%~dp0"
echo === stoex_balancer Ersteinrichtung ===
echo.

REM 1. Python-venv
if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Python-Umgebung wird erstellt...
    py -3 -m venv .venv
    if errorlevel 1 (
        echo [FEHLER] Python 3 nicht gefunden. Bitte von https://python.org installieren.
        pause
        exit /b 1
    )
    .venv\Scripts\python.exe -m pip install --upgrade pip --quiet
    .venv\Scripts\python.exe -m pip install -e ".[dev]"
    if errorlevel 1 (
        echo [FEHLER] pip install fehlgeschlagen.
        pause
        exit /b 1
    )
    echo [1/3] Python-Umgebung bereit.
) else (
    echo [1/3] Python-Umgebung bereits vorhanden -- uebersprungen.
)

REM 2. Node-Module
if not exist "frontend\node_modules" (
    echo [2/3] Node-Module werden installiert...
    cd frontend
    npm install
    cd /d "%~dp0"
    if errorlevel 1 (
        echo [FEHLER] npm install fehlgeschlagen. Node.js installiert?
        pause
        exit /b 1
    )
    echo [2/3] Node-Module bereit.
) else (
    echo [2/3] Node-Module bereits vorhanden -- uebersprungen.
)

REM 3. Frontend bauen
echo [3/3] Frontend wird gebaut...
cd frontend
npm run build
cd /d "%~dp0"
if errorlevel 1 (
    echo [FEHLER] Frontend-Build fehlgeschlagen.
    pause
    exit /b 1
)
echo [3/3] Frontend gebaut.

echo.
echo === Einrichtung abgeschlossen. ===
echo Starte die App jetzt mit: start.bat
echo.
pause
