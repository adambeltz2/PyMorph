@echo off
rem Start PyMorph Studio with one double-click on Windows.
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  set "PY=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
  set "PY=venv\Scripts\python.exe"
) else (
  set "PY=python"
)
"%PY%" app.py %*
if errorlevel 1 pause
