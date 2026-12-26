@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "TABLE_MODEL="
set "TABLE_API_KEY="
set "TABLE_BASE_URL="
set "PORT=8876"
py -3 -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto launchpy
python -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto launchpython
echo Python 3.9+ was not found. Please install Python 3 from python.org and try again.
goto endgame
:launchpy
py -3 -B choose_model.py --lan --open
goto endgame
:launchpython
python -B choose_model.py --lan --open
:endgame
pause
endlocal
