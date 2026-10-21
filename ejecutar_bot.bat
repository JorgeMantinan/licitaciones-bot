@echo off
rem ==========================================================================
rem  Bot de licitaciones de software - lanzador local (Windows)
rem  Ejecuta bot_licitaciones.py con el Python del proyecto (.venv) o con el
rem  Python del sistema como alternativa.
rem  No usar pause cuando se lanza en segundo plano desde ejecutar_silencioso.vbs
rem  IMPORTANTE: este fichero debe quedarse en ASCII puro y con fin de linea
rem  CRLF (cmd.exe falla con acentos UTF-8 despues del chcp 65001).
rem ==========================================================================

setlocal
cd /d "%~dp0"

rem --- Consola en UTF-8 para que se vean bien los acentos y los emojis -----
chcp 65001 >nul 2>&1

rem --- Parametros por defecto ----------------------------------------------
rem Editable: deja el valor vacio para lanzar solo licitaciones, o anade los
rem flags que quieras. Lo que se pase desde fuera (linea de comandos o
rem Programador de Tareas) se suma a estos parametros.
rem   --incluir-agregadas  licitaciones de plataformas autonomas
rem   --incluir-menores    contratos menores
rem   --incluir-consultas  consultas preliminares de mercado
rem   --incluir-ted        avisos de la UE (TED)
set "BOT_ARGS=--perfil autonomo --incluir-agregadas --incluir-menores --incluir-consultas --incluir-ted --abrir-html"

rem --- Preferir el entorno virtual del proyecto si existe ------------------
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if exist "%PYTHON_EXE%" goto :ejecutar

rem --- Fallback: Python del sistema ----------------------------------------
set "PYTHON_EXE=python"
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] No se encontro Python. Instalalo desde https://www.python.org/downloads/
    echo         o crea el entorno virtual con: python -m venv .venv
    set "EXITCODE=1"
    goto :fin
)

:ejecutar
echo.
echo  Bot de licitaciones de software - PLACSP
echo  Interprete: %PYTHON_EXE%
echo  Carpeta   : %~dp0
echo.

rem BOT_ARGS = parametros por defecto de este fichero; los argumentos que se
rem pasen desde fuera se suman a ellos.
"%PYTHON_EXE%" "%~dp0bot_licitaciones.py" %BOT_ARGS% %*
set "EXITCODE=%ERRORLEVEL%"

if not "%EXITCODE%"=="0" (
    echo.
    echo [ERROR] El bot finalizo con codigo de salida %EXITCODE%.
    echo         Revisa el registro en: %~dp0licitaciones_bot.log
)

:fin
rem Solo mantenemos la ventana abierta si el usuario hizo doble clic.
rem El script VBS define BOT_SILENCIOSO para evitar ventanas ocultas colgadas.
if not defined BOT_SILENCIOSO (
    echo.
    pause
)

endlocal & exit /b %EXITCODE%
