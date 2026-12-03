@echo off
setlocal
cd /d "%~dp0"
set "SCRIPT=%~dp0ONYX-Pro_Release_Manager_v1.0.1.py"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%SCRIPT%"
    set "STATUS=%errorlevel%"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python 3 no esta instalado o no esta disponible en PATH.
        echo Instala Python 3 y asegurate de incluir Tcl/Tk.
        pause
        exit /b 1
    )
    python "%SCRIPT%"
    set "STATUS=%errorlevel%"
)

if not "%STATUS%"=="0" (
    echo.
    echo ONYX-Pro Release Manager termino con un error (codigo %STATUS%).
    pause
)
endlocal
