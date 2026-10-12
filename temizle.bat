@echo off
rem Diskte yer acar: yarim kalan montajin gecici dosyalari, secilmeyen klipler ve onizlemeler.
rem   temizle.bat          (kurgu parcalari kalir, montaj hizli olur)
rem   temizle.bat --hepsi  (her sey; sadece videolar, sesler ve secilen klipler kalir)
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
cd /d "%~dp0"
"%PY%" -m uretici.temizle %1
