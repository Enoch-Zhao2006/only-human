@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".build-venv\Scripts\python.exe" (
    py -3.13 -m venv .build-venv || exit /b 1
)
".build-venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements-build.txt || exit /b 1
".build-venv\Scripts\python.exe" -B -m unittest -v || exit /b 1
".build-venv\Scripts\python.exe" -B build.py || exit /b 1
echo Ready in release\
endlocal
