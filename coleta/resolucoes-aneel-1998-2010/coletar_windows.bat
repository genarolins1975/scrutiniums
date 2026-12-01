@echo off
rem Dois cliques no Explorer rodam a coleta nesta pasta.
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 goto com_py
where python >nul 2>nul
if not errorlevel 1 goto com_python
echo Python 3 nao encontrado. Instale em https://www.python.org/downloads/ marcando "Add python.exe to PATH" e rode de novo.
goto fim
:com_py
py -3 coletar.py %*
goto fim
:com_python
python coletar.py %*
:fim
echo.
pause
