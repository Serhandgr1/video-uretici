@echo off
rem Belgeden (Word .docx, PDF, Markdown, .txt) animasyonlu sunum videosu yapar. Ayrintilar: SUNUM_KILAVUZU.md
rem   sunum_yap.bat "C:\...\belge.docx"                    otomatik: belgenin yapisindan sahneler, sonra video
rem   sunum_yap.bat "C:\...\belge.pdf" --sadece-plan       sadece sahne plani (sunum\<ad>\plan.json)
rem   sunum_yap.bat "C:\...\belge.pdf" --plan sunum\<ad>\plan.json             o plandan video
rem   sunum_yap.bat "C:\...\belge.pdf" --plan sunum\<ad>\plan.json --kareler   her sahneden bir kontrol karesi
rem Cikti: sunum\<ad>\<ad>.mp4   (islemcide cizilir, ekran karti kullanilmaz)
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "PY=python"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if "%~1"=="" (
    echo Kullanim: sunum_yap.bat "belge.docx|pdf|md" [--sadece-plan] [--plan plan.json] [--kareler]
    exit /b 1
)
set "PYTHONPATH=%~dp0"
"%PY%" -m uretici.sunum %*
