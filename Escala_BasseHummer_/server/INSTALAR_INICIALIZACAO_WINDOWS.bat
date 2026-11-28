@echo off
setlocal
cd /d "%~dp0"
if not exist "INICIAR_COM_ICONE.vbs" (
  echo ERRO: INICIAR_COM_ICONE.vbs nao encontrado.
  pause
  exit /b 1
)
if not exist "INSTALAR_INICIALIZACAO_WINDOWS.vbs" (
  echo ERRO: INSTALAR_INICIALIZACAO_WINDOWS.vbs nao encontrado.
  pause
  exit /b 1
)
cscript //nologo "%~dp0INSTALAR_INICIALIZACAO_WINDOWS.vbs"
if errorlevel 1 (
  echo Nao foi possivel criar o atalho na pasta Inicializar do Windows.
  pause
  exit /b 1
)
echo.
echo Inicializacao automatica configurada para este usuario do Windows.
echo O gerenciador iniciara em segundo plano e abrira o navegador apos confirmar o servidor.
echo O atalho chama diretamente o gerenciador, sem encadear outro BAT.
pause
