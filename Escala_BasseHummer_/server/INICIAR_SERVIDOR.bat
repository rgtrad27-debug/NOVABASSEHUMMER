@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title ESCALA BASSEHUMMER - INICIAR SERVIDOR

echo =====================================================
echo   ESCALA BASSEHUMMER - INICIALIZACAO
echo =====================================================
echo.

REM O ambiente virtual nao e portavel entre computadores. Se estiver ausente
REM ou quebrado, ele sera recriado sem tocar na pasta data nem no banco.
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" (
  "%PY%" -c "import sys; print(sys.executable)" >nul 2>&1
  if errorlevel 1 (
    echo Ambiente Python antigo ou invalido. Recriando...
    rmdir /s /q .venv
  )
)

if not exist "%PY%" (
  where py >nul 2>&1
  if errorlevel 1 (
    echo ERRO: Python nao encontrado.
    echo Instale Python 3.11 ou superior e marque Add Python to PATH.
    pause
    exit /b 1
  )
  echo Criando ambiente Python neste computador...
  py -3 -m venv .venv
  if errorlevel 1 (
    echo ERRO: nao foi possivel criar o ambiente Python.
    pause
    exit /b 1
  )
)

"%PY%" -c "import sys; import pip" >nul 2>&1
if errorlevel 1 (
  echo ERRO: ambiente Python nao iniciou corretamente.
  echo Apague somente a pasta server\.venv e execute este arquivo novamente.
  pause
  exit /b 1
)

echo Verificando dependencias do servidor...
"%PY%" -c "import fastapi,uvicorn,openpyxl,multipart,xlrd" >nul 2>&1
if errorlevel 1 (
  echo Instalando dependencias. A primeira instalacao exige internet...
  "%PY%" -m pip install --upgrade pip
  if errorlevel 1 goto :pip_error
  "%PY%" -m pip install -r requirements.txt
  if errorlevel 1 goto :pip_error
)

"%PY%" -c "import fastapi,uvicorn,openpyxl,multipart,xlrd" >nul 2>&1
if errorlevel 1 goto :pip_error

if not exist "INICIAR_COM_ICONE.vbs" (
  echo ERRO: INICIAR_COM_ICONE.vbs nao encontrado.
  pause
  exit /b 1
)
if not exist "GERENCIADOR_BANDEJA.ps1" (
  echo ERRO: GERENCIADOR_BANDEJA.ps1 nao encontrado.
  pause
  exit /b 1
)

netsh advfirewall firewall add rule name="Escala BasseHummer Servidor 8765" dir=in action=allow protocol=TCP localport=8765 profile=private >nul 2>&1
netsh advfirewall firewall add rule name="Escala BasseHummer Descoberta 8766" dir=in action=allow protocol=UDP localport=8766 profile=private >nul 2>&1

echo Iniciando gerenciador, servidor e navegador...
start "" "%SystemRoot%\System32\wscript.exe" "%~dp0INICIAR_COM_ICONE.vbs"
echo.
echo O gerenciador vai aguardar o painel responder e depois abrir o navegador.
echo Se ocorrer erro, consulte inicializacao_servidor.log nesta pasta.
timeout /t 3 >nul
exit /b 0

:pip_error
echo.
echo ERRO ao instalar ou validar as dependencias Python.
echo Verifique a internet e execute novamente este arquivo.
pause
exit /b 1
