@echo off
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
set "PYTHON_EXE=%SCRIPT_DIR%.venv\Scripts\python.exe"
set "PYTHONPATH=%SCRIPT_DIR%src"

if not exist "%PYTHON_EXE%" (
    echo [ERROR] No se encontro el entorno virtual en: %PYTHON_EXE%
    pause
    exit /b 1
)

REM Caso 1: Doble clic sin argumentos -> modo interactivo simple
if "%~1"=="" (
    echo ============================================
    echo   Panorama CLI - Ensamblador de Panoramas
    echo ============================================
    echo.
    set /p "INPUT_DIR=Arrastra aqui la carpeta con fotos o escribe la ruta: "
    set "INPUT_DIR=!INPUT_DIR:"=!"
    if "!INPUT_DIR!"=="" (
        echo No se indico ninguna carpeta.
        pause
        exit /b 1
    )
    set /p "PROJ=Proyeccion [spherical / cylindrical / perspective] (Enter = cylindrical): "
    if "!PROJ!"=="" set "PROJ=cylindrical"
    set "OUT_FILE=!INPUT_DIR!\panorama_salida.jpg"
    echo.
    "%PYTHON_EXE%" -m panorama.cli "!INPUT_DIR!" -o "!OUT_FILE!" -p "!PROJ!" -d sift --crop auto
    echo.
    pause
    exit /b %ERRORLEVEL%
)

REM Caso 2: Se arrastro una sola carpeta sobre el .bat (sin flags adicionales)
if "%~2"=="" if exist "%~1\" (
    set "INPUT_DIR=%~1"
    if "!INPUT_DIR:~-1!"=="\" set "INPUT_DIR=!INPUT_DIR:~0,-1!"
    set "OUT_FILE=!INPUT_DIR!\panorama_salida.jpg"
    echo Procesando carpeta: !INPUT_DIR!
    echo Salida: !OUT_FILE!
    echo.
    "%PYTHON_EXE%" -m panorama.cli "!INPUT_DIR!" -o "!OUT_FILE!" -p cylindrical -d sift --crop auto
    echo.
    pause
    exit /b %ERRORLEVEL%
)

REM Caso 3: Ejecucion directa desde terminal con argumentos completos
"%PYTHON_EXE%" -m panorama.cli %*
exit /b %ERRORLEVEL%
