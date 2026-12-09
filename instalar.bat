@echo off
REM Instala tudo na primeira vez
cd /d %~dp0
python -m venv .venv
call .venv\Scripts\activate.bat
pip install -r requirements.txt
python -m pytest -q
pause
