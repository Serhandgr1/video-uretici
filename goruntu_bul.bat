@echo off
rem Sadece goruntu: klipler aranir, onay sayfasinda secersin, secim kaydedilir (video yapilmaz).
rem   goruntu_bul.bat metin.txt [ek ayarlar]
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
rem the real python.exe, not the Microsoft Store shortcut (that one shows "Checking for updates" every time)
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: goruntu_bul.bat metin.txt [ek ayarlar]
    exit /b 1
)
rem below-normal priority: the computer stays responsive
start "" /b /wait /belownormal "%PY%" "%~dp0onayli_video.py" --script "%~f1" --stage footage %2 %3 %4 %5 %6 %7 %8 %9
