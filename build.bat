@echo off
rem Rebuilds OptionsChainSpotter.exe from the source (needs Python 3.10+ installed).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\python -m pip install -q -r requirements.txt pyinstaller
.venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name OptionsChainSpotter ^
  --icon app_icon.ico --add-data "app_icon.ico;." --collect-all winrt app.py
copy /y dist\OptionsChainSpotter.exe . >nul
echo.
echo Built OptionsChainSpotter.exe
pause
