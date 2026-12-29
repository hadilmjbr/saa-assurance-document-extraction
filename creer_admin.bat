@echo off
title SAA OCR - Creer un administrateur
cd /d "%~dp0"
"venv\Scripts\python.exe" backend\creer_admin.py
pause
