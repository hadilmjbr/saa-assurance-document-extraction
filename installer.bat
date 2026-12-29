@echo off
title SAA OCR - Installation
cd /d "%~dp0"
echo ==============================================================
echo   Installation de la plateforme SAA OCR
echo   (a lancer une seule fois sur le serveur, connecte a Internet)
echo ==============================================================
echo.

rem ---- 1. Python 3.9
set "PY="
py -3.9 --version >nul 2>nul && set "PY=py -3.9"
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,9) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [ERREUR] Python 3.9 introuvable.
    echo          Installez Python 3.9 64 bits depuis https://www.python.org/downloads/release/python-3913/
    echo          en cochant "Add Python to PATH", puis relancez installer.bat.
    pause
    exit /b 1
)
echo [1/6] Python 3.9 trouve.

rem ---- 2. Environnement Python et bibliotheques
if not exist "venv\Scripts\python.exe" (
    echo [2/6] Creation de l'environnement Python ^(venv^)...
    %PY% -m venv venv || goto erreur
) else (
    echo [2/6] Environnement Python deja present.
)
echo       Installation des bibliotheques ^(plusieurs minutes, environ 2 Go^)...
"venv\Scripts\python.exe" -m pip install --upgrade pip || goto erreur
"venv\Scripts\python.exe" -m pip install -r requirements.txt || goto erreur

rem ---- 3. Fichier de configuration .env
if not exist ".env" (
    copy ".env.example" ".env" >nul
    "venv\Scripts\python.exe" -c "import re,secrets; p='.env'; t=open(p,encoding='utf-8').read(); open(p,'w',encoding='utf-8').write(re.sub(r'(?m)^SAA_CLE_SECRETE=.*$', 'SAA_CLE_SECRETE='+secrets.token_hex(32), t))"
    echo [3/6] Fichier .env cree ^(cle secrete generee^). Il va s'ouvrir dans le Bloc-notes :
    echo       renseignez au minimum SAA_BDD_MOT_DE_PASSE, SAA_URL_PUBLIQUE et la partie SMTP,
    echo       enregistrez, fermez le Bloc-notes puis revenez ici.
    notepad ".env"
    pause
) else (
    echo [3/6] Fichier .env deja present.
)

rem ---- 4. Interface web
if not exist "frontend\dist\index.html" (
    echo [4/6] Construction de l'interface web...
    where npm >nul 2>nul || (
        echo [ERREUR] Node.js est necessaire pour construire l'interface : https://nodejs.org ^(version LTS^)
        goto erreur
    )
    pushd frontend
    call npm ci || call npm install || (popd & goto erreur)
    call npm run build || (popd & goto erreur)
    popd
) else (
    echo [4/6] Interface web deja construite.
)

rem ---- 5. Base de donnees + modeles OCR + verification
echo [5/6] Verification, creation des tables et telechargement des modeles OCR ^(environ 330 Mo^)...
"venv\Scripts\python.exe" backend\verifier_installation.py --modeles
if errorlevel 1 (
    echo.
    echo Corrigez les ERREURS ci-dessus ^(souvent : fichier .env ou PostgreSQL^) puis relancez installer.bat.
    pause
    exit /b 1
)

rem ---- 6. Premier administrateur
echo.
"venv\Scripts\python.exe" -c "import sys; sys.path.insert(0,'backend'); import auth; sys.exit(0 if auth.installation_necessaire() else 1)"
if not errorlevel 1 (
    echo [6/6] Creation du premier compte administrateur :
    "venv\Scripts\python.exe" backend\creer_admin.py
) else (
    echo [6/6] Un administrateur existe deja.
)

echo.
echo ==============================================================
echo   Installation terminee.
echo   Lancez lancer_serveur.bat pour demarrer l'application.
echo ==============================================================
pause
exit /b 0

:erreur
echo.
echo [ERREUR] L'installation s'est arretee ^(voir le message ci-dessus^).
pause
exit /b 1
