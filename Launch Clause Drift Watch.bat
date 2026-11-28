@echo off
REM Clause Drift Watch launcher for Windows. Double-click it.
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>nul
if errorlevel 1 (
  echo Clause Drift Watch needs Python 3.10 or newer. Download it from https://www.python.org/downloads/
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe (
  echo First run: setting up Clause Drift Watch...
  %PY% -m venv .venv || goto :fail
  .venv\Scripts\python -m pip install -q --upgrade pip
  .venv\Scripts\python -m pip install -q -r requirements.txt || goto :fail
)
.venv\Scripts\python -m clausedriftwatch serve %*
exit /b 0
:fail
echo Setup failed.
pause
exit /b 1
