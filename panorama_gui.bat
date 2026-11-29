@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "PYTHONW_EXE=%SCRIPT_DIR%.venv\Scripts\pythonw.exe"
set "PYTHON_EXE=%SCRIPT_DIR%.venv\Scripts\python.exe"
set "PYTHONPATH=%SCRIPT_DIR%src"

if exist "%PYTHONW_EXE%" (
    start "" "%PYTHONW_EXE%" -m panorama.gui
    exit /b 0
)

if exist "%PYTHON_EXE%" (
    "%PYTHON_EXE%" -m panorama.gui
    exit /b %ERRORLEVEL%
)

echo [ERROR] No se encontro el entorno virtual en: %SCRIPT_DIR%.venv
pause
exit /b 1
