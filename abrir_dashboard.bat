@echo off
cd /d %~dp0
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8000"
if exist netqoe_final.db (python -m netqoe servidor --db netqoe_final.db) else (python -m netqoe servidor)
echo.
echo Se apareceu algum erro acima, tire um print desta janela.
pause
