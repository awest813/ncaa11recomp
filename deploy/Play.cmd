@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where py >nul 2>&1
if not errorlevel 1 (
  py -3 serve.py --open
) else (
  python serve.py --open
)
if errorlevel 1 (
  echo Check that Python 3.9 or later is installed and the ZIP was extracted.
  pause
  exit /b 1
)
