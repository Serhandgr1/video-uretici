@echo off
rem Bitmis videodan dikey Shorts yapar (en carpici cumleler, kelime kelime altyazi).
rem   shorts_yap.bat metin.txt [--count 6] [--pick 2,5,9]
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: shorts_yap.bat metin.txt [--count 6] [--pick 2,5,9]
    exit /b 1
)
cd /d "%~dp0"
start "" /b /wait /belownormal "%PY%" -m uretici.shorts --script "%~f1" %2 %3 %4 %5 %6 %7 %8 %9
