@echo off
rem Kendi kisa metninden dikey Short yapar (soru buyuk ortada, sonra alttan altyazi, her cumleye kendi goruntusu).
rem   Once: seslendir.bat kisalar\kisa_X.txt  ve  goruntu_bul.bat kisalar\kisa_X.txt
rem   Sonra: kisa_yap.bat kisalar\kisa_X.txt
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: kisa_yap.bat kisalar\kisa_X.txt
    exit /b 1
)
set "PYTHONPATH=%~dp0"
"%PY%" -m uretici.kisa --script %*
