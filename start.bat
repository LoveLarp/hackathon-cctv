@echo off
rem One-click start. First run downloads a portable Python 3.12 into .runtime\ and the
rem libraries into .venv\ (internet needed once, a few minutes). Nothing is installed system-wide.
cd /d "%~dp0"
set "PY=.runtime\python\python.exe"
if not exist "%PY%" (
  echo Downloading portable Python 3.12 ...
  if not exist .runtime mkdir .runtime
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -Uri 'https://github.com/astral-sh/python-build-standalone/releases/download/20241016/cpython-3.12.7+20241016-x86_64-pc-windows-msvc-install_only.tar.gz' -OutFile '.runtime\python.tar.gz'"
  if errorlevel 1 goto :fail
  tar -xzf .runtime\python.tar.gz -C .runtime
  if errorlevel 1 goto :fail
  del .runtime\python.tar.gz
)
"%PY%" run.py %*
if errorlevel 1 goto :fail
goto :eof
:fail
echo.
echo Something went wrong. Check the internet connection and send the text above.
pause
