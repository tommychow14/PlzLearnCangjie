@echo off
setlocal
cd /d "%~dp0"
rem Build dist\PlzLearnCangjie\PlzLearnCangjie.exe (PyInstaller onedir, no console).
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv || (echo venv failed & pause & exit /b 1)
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
".venv\Scripts\python.exe" -m pip install pyinstaller
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir ^
  --windowed --name PlzLearnCangjie ^
  --collect-all sherpa_onnx --collect-all sounddevice ^
  bootstrap.py
if errorlevel 1 (echo PyInstaller build failed & pause & exit /b 1)
copy /y custom_dict.json "dist\PlzLearnCangjie\custom_dict.json" >nul
copy /y dictionary.json "dist\PlzLearnCangjie\dictionary.json" >nul
echo.
echo Built: dist\PlzLearnCangjie\PlzLearnCangjie.exe
echo First launch: click the model download button, about 163 MB once.
pause
endlocal
