@echo off
setlocal

REM Abre a interface gráfica do Gerador de Massa CNPJ
set "ROOT=%~dp0"

REM Preferir Python da venv local (.venv) se existir
if exist "%ROOT%.venv\Scripts\python.exe" (
  "%ROOT%.venv\Scripts\python.exe" "%ROOT%cnpj_generator\main.py"
) else (
  python "%ROOT%cnpj_generator\main.py"
)

if errorlevel 1 (
  echo.
  echo Ocorreu um erro ao iniciar a GUI.
  echo Dica: confirme se a .venv existe e se as dependencias foram instaladas.
  pause
)

endlocal
