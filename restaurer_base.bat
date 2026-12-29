@echo off
title SAA OCR - Restauration de la base de donnees
cd /d "%~dp0"
rem Utilisation : glisser un fichier .dump sur restaurer_base.bat, ou : restaurer_base.bat chemin\fichier.dump
if "%~1"=="" (
    echo Utilisation : restaurer_base.bat chemin\vers\saa_ocr_AAAA-MM-JJ_HHhMM.dump
    echo ^(ou faites glisser le fichier .dump sur restaurer_base.bat^)
    pause
    exit /b 1
)
"venv\Scripts\python.exe" backend\sauvegarde.py restaurer "%~1"
pause
