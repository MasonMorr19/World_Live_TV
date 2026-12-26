@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe (set PY=.venv\Scripts\python.exe) else (set PY=python)
echo This explicitly downloads the chosen speech model and English translation model if missing.
echo 1 Turkish  2 Bashkort  3 Tatar  4 Russian  5 Tagalog
choice /C 12345 /N /M "Choose: "
if errorlevel 5 (set LANG=tl) else if errorlevel 4 (set LANG=ru) else if errorlevel 3 (set LANG=tt) else if errorlevel 2 (set LANG=ba) else (set LANG=tr)
%PY% caption_worker.py --language %LANG% --prepare
pause
