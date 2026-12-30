@echo off
setlocal
cd /d "%~dp0"
rem PlzLearnCangjie zero-config launcher: creates .venv and installs deps once.
rem Normal launch uses pythonw.exe so NO Cmd window stays open.
rem With CLI arguments (e.g. --self-test) it stays in this console.
if exist ".venv\Scripts\pythonw.exe" if "%~1"=="" (
  start "" ".venv\Scripts\pythonw.exe" app.py
  exit /b 0
)
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo [PlzLearnCangjie] Python not found. Install Python 3.10+ from python.org
  echo and tick "Add python.exe to PATH", then run this file again.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo [PlzLearnCangjie] First run: creating virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (echo venv creation failed & pause & exit /b 1)
  echo [PlzLearnCangjie] Installing dependencies (sherpa-onnx, sounddevice, numpy)...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (echo dependency install failed & pause & exit /b 1)
)
if "%~1"=="" (
  start "" ".venv\Scripts\pythonw.exe" app.py
  exit /b 0
)
".venv\Scripts\python.exe" app.py %*
exit /b %errorlevel%
