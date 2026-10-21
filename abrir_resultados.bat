@echo off
rem ==========================================================================
rem  Abre el informe visual (HTML) con Google Chrome.
rem  Uso:  abrir_resultados.bat [prefijo_de_salida]
rem  IMPORTANTE: ASCII puro y fin de linea CRLF (igual que ejecutar_bot.bat).
rem ==========================================================================
setlocal
cd /d "%~dp0"

set "PREFIJO=%~1"
if not defined PREFIJO set "PREFIJO=licitaciones_encontradas"

if not exist "%PREFIJO%.html" goto :falta

rem --- Buscar Google Chrome: registro de Windows y carpetas tipicas ---------
set "CHROME="
for /f "tokens=2*" %%A in ('reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe" /ve 2^>nul') do set "CHROME=%%B"
if not defined CHROME for /f "tokens=2*" %%A in ('reg query "HKLM\Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe" /ve 2^>nul') do set "CHROME=%%B"
if not defined CHROME if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not defined CHROME if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not defined CHROME if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe"

if defined CHROME (
    start "" "%CHROME%" "%CD%\%PREFIJO%.html"
    exit /b 0
)

rem --- Sin Chrome instalado: se abre con el navegador por defecto ----------
start "" "%CD%\%PREFIJO%.html"
exit /b 0

:falta
echo.
echo [AVISO] No se encuentra el fichero %PREFIJO%.html
echo         Ejecuta primero el bot:  ejecutar_bot.bat
echo.
pause
exit /b 1
