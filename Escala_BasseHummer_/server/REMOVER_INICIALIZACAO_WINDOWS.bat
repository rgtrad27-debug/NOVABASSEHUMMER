@echo off
setlocal
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
if exist "%STARTUP%\Escala BasseHummer Servidor.lnk" del "%STARTUP%\Escala BasseHummer Servidor.lnk"
echo Inicializacao automatica removida.
pause
