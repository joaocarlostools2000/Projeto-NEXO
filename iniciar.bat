@echo off
chcp 65001 >nul
REM NEXO - prepara o ambiente (se preciso) e inicia o simulador.
cd /d "%~dp0"

REM Confere se os arquivos foram extraidos do .zip (rodar de dentro do zip nao funciona)
if not exist "app.py" (
  echo [ERRO] app.py nao encontrado. Extraia o .zip inteiro antes de executar.
  pause & exit /b 1
)

REM Encontra o Python: "py" (launcher do Windows) ou "python"
set PY=
py -3 --version >nul 2>&1 && set PY=py -3
if not defined PY python --version >nul 2>&1 && set PY=python
if not defined PY (
  echo [ERRO] Python nao encontrado. Instale o Python 3.10 ou mais novo em https://www.python.org/downloads/
  echo        e marque a opcao "Add python.exe to PATH" na instalacao.
  pause & exit /b 1
)

REM Um .venv copiado de outro computador nao funciona: testa e recria se preciso
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1 || (
    echo Ambiente .venv invalido (copiado de outro computador?^). Recriando...
    rmdir /s /q .venv
  )
) else (
  if exist ".venv" rmdir /s /q .venv
)
if not exist ".venv" (
  echo Criando ambiente virtual...
  %PY% -m venv .venv || ( echo [ERRO] Falha ao criar o .venv. & pause & exit /b 1 )
)

echo Instalando/conferindo bibliotecas...
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || (
  echo [ERRO] Falha ao instalar as bibliotecas. Verifique a internet ou o proxy da rede.
  pause & exit /b 1
)

".venv\Scripts\python.exe" diagnostico.py --rapido

REM Primeiro uso neste computador: cria o administrador
".venv\Scripts\python.exe" -c "import auth,sys; auth.iniciar_banco(); sys.exit(0 if auth.contar_administradores_ativos() else 1)" || (
  echo.
  echo Nenhum administrador neste computador. Vamos criar o seu acesso:
  ".venv\Scripts\python.exe" criar_admin.py
)

REM Abre o navegador alguns segundos depois do servidor subir
start "" cmd /c "timeout /t 5 >nul & start http://127.0.0.1:5000"
echo.
echo Para encerrar o NEXO, feche esta janela ou pressione Ctrl+C.
".venv\Scripts\python.exe" app.py
pause
