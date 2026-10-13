@echo off
rem Ayni paket, ama klipleri onay sayfasinda sen secersin; onaydan sonrasi otomatik
rem   onayli_paket_yap.bat metin.txt      (yarida kalirsa ayni komutu yeniden calistir: biten adimlar atlanir)
rem   Baslik, kapak yazisi ve Shorts metnin basindaki [PAKET ...] satirlarindan (bkz. uretici\paket.py)
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: onayli_paket_yap.bat metin.txt
    exit /b 1
)
set "PYTHONPATH=%~dp0"
start "" /b /wait /belownormal "%PY%" -m uretici.paket --onay --script %*
