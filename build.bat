@echo off
rem Build AutoFisher.exe (one file, no console window) into this folder.
rem Needs:  pip install -r requirements.txt pyinstaller
rem The exe keeps config.json, autofish.log, check.png and stop.png next to itself.
cd /d "%~dp0"
set "APP_NAME=AutoFisher"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name "%APP_NAME%" --collect-submodules winrt ^
    --add-data "%~dp0glyphs.npz;." --add-data "%~dp0labels.npz;." ^
    --distpath . --workpath build --specpath build autofish.py
