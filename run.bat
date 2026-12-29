@echo off
setlocal
cd /d "%~dp0"
rem PlzLearnCangjie zero-config launcher: creates .venv and installs deps once.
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
".venv\Scripts\python.exe" app.py %*
if errorlevel 1 (
  echo.
  echo [PlzLearnCangjie] Exited with an error. See yuevoice.log in this folder.
  pause
)
endlocal
