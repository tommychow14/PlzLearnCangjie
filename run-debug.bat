@echo off
setlocal
cd /d "%~dp0"
rem Diagnostic launcher: console stays open, every error is visible.
rem Use this when the normal launch crashes with no log, and screenshot
rem or copy everything printed here.
echo === PlzLearnCangjie debug launch ===
echo Folder: %CD%
where py
py -3 --version
if exist ".venv\Scripts\python.exe" (
  echo venv python:
  ".venv\Scripts\python.exe" --version
  ".venv\Scripts\python.exe" -c "import tkinter; print('tkinter OK', tkinter.TkVersion)"
  echo --- starting app (close GUI to finish) ---
  ".venv\Scripts\python.exe" bootstrap.py %*
) else (
  echo No .venv found - run run.bat first to install dependencies.
  py -3 bootstrap.py %*
)
echo.
echo Exit code: %ERRORLEVEL%
echo Log files: yuevoice.log in this folder, %%TEMP%%\PlzLearnCangjie.log
pause
endlocal
