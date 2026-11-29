@echo off
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
set "PYTHON_EXE=%SCRIPT_DIR%.venv\Scripts\python.exe"
set "VERSION=0.3.6"

if not exist "%PYTHON_EXE%" (
    echo [ERROR] No se encontro el entorno virtual en: %SCRIPT_DIR%.venv
    exit /b 1
)

echo [1/3] Verificando PyInstaller...
"%PYTHON_EXE%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo Instalando PyInstaller en .venv...
    "%PYTHON_EXE%" -m pip install pyinstaller
    if errorlevel 1 exit /b 1
)

echo [2/3] Generando ejecutable portable Panorama v%VERSION%...
"%PYTHON_EXE%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onedir ^
    --windowed ^
    --name Panorama ^
    --icon "%SCRIPT_DIR%assets\panorama.ico" ^
    --add-data "%SCRIPT_DIR%assets;assets" ^
    --paths "%SCRIPT_DIR%src" ^
    "%SCRIPT_DIR%src\panorama\gui.py"
if errorlevel 1 exit /b 1

echo [3/3] Empaquetando archivo ZIP portable...
if not exist "%SCRIPT_DIR%release" mkdir "%SCRIPT_DIR%release"
set "ZIP_PATH=%SCRIPT_DIR%release\Panorama-v%VERSION%-win64-portable.zip"
if exist "%ZIP_PATH%" del /f /q "%ZIP_PATH%"

powershell -NoProfile -Command "Compress-Archive -Path '%SCRIPT_DIR%dist\Panorama\*' -DestinationPath '%ZIP_PATH%' -Force"
if errorlevel 1 exit /b 1

echo.
echo [OK] Ejecutable portable generado:
echo      Carpeta: %SCRIPT_DIR%dist\Panorama\Panorama.exe
echo      Archivo: %ZIP_PATH%
exit /b 0
