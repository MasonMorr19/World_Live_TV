@echo off
cd /d "%~dp0"
echo Installing only software dependencies into this repo's virtual environment.
python -m venv .venv || exit /b 1
.venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
echo Next: run Prepare-Models-Windows.bat once per language family.
pause
