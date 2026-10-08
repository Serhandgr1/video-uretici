@echo off
rem Onayli mod: her sey otomatik hazirlanir, sonra tarayicida bir onay sayfasi acilir.
rem Orada seslendirmeyi dinler, klipleri secer/cikarir, muzigi dinlersin; "Onayla" deyince video uretilir.
rem   onayli_video_yap.bat metin.txt
rem   onayli_video_yap.bat metin.txt --sections 1     (sadece 1. bolum)
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
rem the real python.exe, not the Microsoft Store shortcut (that one shows "Checking for updates" every time)
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: onayli_video_yap.bat metin.txt [ek ayarlar]
    exit /b 1
)
rem below-normal priority: the computer stays responsive while the video is being made
start "" /b /wait /belownormal "%PY%" "%~dp0onayli_video.py" --script "%~f1" %2 %3 %4 %5 %6 %7 %8 %9
