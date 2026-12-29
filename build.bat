@echo off
cd /d "%~dp0"
py -3 -m venv .venv || goto :err
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt || goto :err
python -m unittest test_core || goto :err
pyinstaller --noconfirm --clean --onefile --windowed --name "RGB FAN CONTROL" app.py || goto :err
echo Hazir: dist\RGB FAN CONTROL.exe
pause
exit /b 0
:err
echo HATA: yukaridaki mesaji kontrol edin.
pause
exit /b 1
