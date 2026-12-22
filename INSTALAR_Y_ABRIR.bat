@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" --version
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" server.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Error de instalacion o inicio. Compruebe py -3.12 --version y el registro superior.
pause
exit /b 1
