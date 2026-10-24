@echo off
rem Kendi gorselini uret (yapay zeka, bu bilgisayarda, ucretsiz). Ingilizce yazarsan daha iyi anlar.
rem   gorsel_yap.bat "an ancient Egyptian cat statue in a temple at night"
rem Sonuc: benim_uretimlerim\ klasorune kaydedilir (2560x1440). Bitince ekran karti serbest kalir.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: gorsel_yap.bat "ne cizilsin (Ingilizce daha iyi)"
    exit /b 1
)
set "PYTHONPATH=%~dp0"
for /f %%t in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set TS=%%t
"%PY%" -m uretici.ai_gorsel "%~1" "%~dp0benim_uretimlerim\gorsel_%TS%.png" %RANDOM%
echo.
echo Kaydedildi: benim_uretimlerim\gorsel_%TS%.png
start "" "%~dp0benim_uretimlerim\gorsel_%TS%.png"
