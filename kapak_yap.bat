@echo off
rem YouTube kapak resmi yapar (1920x1080, en fazla 3 kelime, telefon onizlemesi de kaydedilir).
rem   kapak_yap.bat gunesimiz_30dk --clip nasa_...mp4 --at 24 --text "1 Milyon|Dunya" [--size 1.0] [--x 0.71] [--cut none]
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: kapak_yap.bat video_klasoru --clip dosya --at saniye --text "Kelime|Kelime"
    exit /b 1
)
set "PYTHONPATH=%~dp0"
"%PY%" -m uretici.kapak --video %*
