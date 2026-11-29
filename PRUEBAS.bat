@echo off
call "%~dp0ABRIR.bat" --pruebas
set "ECG_ESTADO=%errorlevel%"
pause
exit /b %ECG_ESTADO%
