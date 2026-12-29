@echo off
title SAA OCR - Sauvegarde de la base de donnees
cd /d "%~dp0"
rem Cree sauvegardes\saa_ocr_AAAA-MM-JJ_HHhMM.dump (peut etre planifie dans le Planificateur de taches Windows).
"venv\Scripts\python.exe" backend\sauvegarde.py sauvegarder %1
if "%~1"=="" pause
