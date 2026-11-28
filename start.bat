@echo off
cd /d "%~dp0"
where py >/dev/null 2>/dev/null && (py -3.12 run.py %*) || (python run.py %*)
pause
