@echo off
title SAA OCR - Serveur (laisser cette fenetre ouverte)
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo [ERREUR] Application non installee : lancez d'abord installer.bat
    pause
    exit /b 1
)
if not exist ".env" (
    echo [ERREUR] Fichier .env absent : copiez .env.example en .env et remplissez-le ^(voir docs\GUIDE_INSTALLATION.md^)
    pause
    exit /b 1
)
if not exist "frontend\dist\index.html" (
    echo [ERREUR] Interface web absente : lancez installer.bat
    pause
    exit /b 1
)
echo Demarrage du serveur SAA OCR. Laissez cette fenetre ouverte pendant l'utilisation.
echo Les employes ouvrent l'adresse affichee ci-dessous dans leur navigateur.
echo.
"venv\Scripts\python.exe" -u backend\app.py --sans-navigateur %*
echo.
echo Le serveur s'est arrete.
pause
