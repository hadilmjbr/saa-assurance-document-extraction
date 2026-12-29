@echo off
title SAA - Saisie automatique des documents
cd /d "%~dp0"
rem Utilisation sur un seul ordinateur : demarre le serveur et ouvre le navigateur.
rem Pour un serveur partage par plusieurs employes, utiliser lancer_serveur.bat.

if not exist "venv\Scripts\python.exe" (
    echo [ERREUR] Environnement Python introuvable : lancez d'abord installer.bat
    pause
    exit /b 1
)
if not exist ".env" (
    echo [ERREUR] Fichier .env absent : copiez .env.example en .env et remplissez-le ^(voir docs\GUIDE_INSTALLATION.md^)
    pause
    exit /b 1
)
if not exist "frontend\dist\index.html" (
    echo Construction de l'interface React...
    pushd frontend
    call npm install
    call npm run build
    popd
)

echo Demarrage du serveur. Laissez cette fenetre ouverte : le navigateur va s'ouvrir tout seul.
echo.
"venv\Scripts\python.exe" -u backend\app.py %*
echo.
echo Le serveur s'est arrete.
pause
