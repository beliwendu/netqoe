@echo off
REM Edite o nome do local e o plano contratado abaixo
cd /d %~dp0
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python -m netqoe agente --site "Notebook Casa Gabrielle 4g" --tipo residencia --plano-down 3 --plano-up 100
pause
