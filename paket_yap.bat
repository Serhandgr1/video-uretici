@echo off
rem Metinden yuklemeye hazir paket: ses, goruntu (otomatik secim), montaj, Shorts, kapak, YUKLEME.txt
rem   paket_yap.bat metin.txt      (yarida kalirsa ayni komutu yeniden calistir: biten adimlar atlanir)
rem   Baslik, kapak yazisi ve Shorts metnin basindaki [PAKET ...] satirlarindan (bkz. uretici\paket.py)
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: paket_yap.bat metin.txt
    exit /b 1
)
set "PYTHONPATH=%~dp0"
start "" /b /wait /belownormal "%PY%" -m uretici.paket --script %*
