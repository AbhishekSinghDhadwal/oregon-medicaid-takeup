@echo off
rem one command to rebuild the paper's tables and figures, on windows.
rem
rem   oregon            everything
rem   oregon effects    just the main tables
rem   oregon verify     check every number against the published paper
rem
rem the first run makes a private environment under .venv and installs the
rem pinned packages into it. later runs reuse it and start straight away.
setlocal
cd /d "%~dp0"
if not exist ".venv\.installed" (
  where uv >nul 2>&1
  if %errorlevel%==0 (
    echo setting up the environment with uv
    uv venv --python 3.12 .venv >nul
    uv pip install --python .venv\Scripts\python.exe -q -r requirements.txt || exit /b 1
  ) else (
    echo setting up the environment. this takes a minute, once.
    py -3.12 -m venv .venv 2>nul || python -m venv .venv || (
      echo this needs python 3.12 or newer. install it from python.org. 1>&2
      exit /b 1
    )
    .venv\Scripts\python.exe -m pip install -q --upgrade pip
    .venv\Scripts\python.exe -m pip install -q -r requirements.txt || exit /b 1
  )
  echo done > ".venv\.installed"
)
set "PYTHONPATH=%~dp0src;%PYTHONPATH%"
.venv\Scripts\python.exe -m oregon %*
