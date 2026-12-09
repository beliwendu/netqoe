@echo off
cd /d %~dp0
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
start "" http://localhost:8000
if exist netqoe_final.db (python -m netqoe servidor --db netqoe_final.db) else (python -m netqoe servidor)
pause
