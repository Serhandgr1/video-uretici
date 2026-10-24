@echo off
rem Kendi metnini SENIN SESINLE seslendir (yapay zeka, bu bilgisayarda, ucretsiz).
rem   ses_yap.bat "Merhaba, Derin Zaman'a hos geldiniz."
rem   ses_yap.bat metin.txt          (uzun metin icin bir .txt dosyasi ver)
rem Ses ornegi: proje klasorunde ses_ornegi.wav varsa o, yoksa Ulker kaydi kullanilir.
rem Sonuc: benim_uretimlerim\ klasorune .wav olarak kaydedilir. Bitince ekran karti serbest kalir.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
if "%~1"=="" (
    echo Kullanim: ses_yap.bat "okunacak metin"   veya   ses_yap.bat dosya.txt
    exit /b 1
)
for /f %%t in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set TS=%%t
"%~dp0ai_gorsel\ComfyUI_windows_portable\python_embeded\python.exe" "%~dp0uretici\yerel_ses_cli.py" "%~1" "%~dp0benim_uretimlerim\ses_%TS%.wav"
echo.
echo Kaydedildi: benim_uretimlerim\ses_%TS%.wav
start "" "%~dp0benim_uretimlerim\ses_%TS%.wav"
