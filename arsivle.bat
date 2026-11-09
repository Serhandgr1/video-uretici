@echo off
rem Yuklenmis videolari arsiv diskine (USB HDD, D:\DerinZaman) tasir, SSD'de yer acar.
rem   arsivle.bat firavun_30dk nefertiti_35dk   (bu videolar + artik kullanilmayan klipler)
rem   arsivle.bat --deneme firavun_30dk         (sadece ne olacagini gosterir, hicbir sey degismez)
rem   arsivle.bat --klipler                     (sadece klip onbellegi)
rem Once kopyalar, kopyayi kontrol eder, ancak ondan sonra SSD'den siler.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
cd /d "%~dp0"
"%PY%" -m uretici.arsivle %*
