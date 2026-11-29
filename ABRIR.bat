@echo off
setlocal
cd /d "%~dp0"
if defined ECG_PYTHON goto alternativo
for %%P in (".venv\Scripts\python.exe" "..\.venv\Scripts\python.exe") do (
  if exist "%%~P" (
    "%%~P" -c "import numpy,cv2,scipy,openpyxl" >nul 2>&1
    if not errorlevel 1 (
      set "ECG_INTERPRETE=%%~P"
      goto ejecutar
    )
  )
)
if exist "workspace\python-local.txt" (
  set /p "ECG_PYTHON="<"workspace\python-local.txt"
  goto alternativo
)
echo No se encontro el entorno con las dependencias. Ejecute INSTALAR_Y_ABRIR.bat.
pause
exit /b 1
:ejecutar
if /i "%~1"=="--pruebas" (
  "%ECG_INTERPRETE%" -m pytest -q
) else (
  "%ECG_INTERPRETE%" server.py %*
)
exit /b %errorlevel%
:alternativo
if /i "%~1"=="--pruebas" (
  "%ECG_PYTHON%" -c "import sys,pathlib; p=pathlib.Path.cwd();sys.path[:0]=[str(p)]+[str(s) for s in [p/'.venv/Lib/site-packages',p.parent/'.venv/Lib/site-packages'] if s.is_dir()];import pytest;sys.exit(pytest.main(['-q']))"
) else (
  "%ECG_PYTHON%" -c "import sys,pathlib,runpy;p=pathlib.Path.cwd();sys.path[:0]=[str(p)]+[str(s) for s in [p/'.venv/Lib/site-packages',p.parent/'.venv/Lib/site-packages'] if s.is_dir()];runpy.run_path('server.py',run_name='__main__')" %*
)
exit /b %errorlevel%
