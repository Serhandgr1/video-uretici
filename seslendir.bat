@echo off
rem Sadece seslendirme: videolar\<ad>\ses\ (ses_tam.wav + bolum_NN.wav), telaffuz kontrolu dahil.
rem   seslendir.bat metin.txt [ek ayarlar]
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
if "%~1"=="" (
    echo Kullanim: seslendir.bat metin.txt [ek ayarlar]
    exit /b 1
)
rem below-normal priority: the computer stays responsive
start "" /b /wait /belownormal python "%~dp0make_video.py" --script "%~f1" --stage voice %2 %3 %4 %5 %6 %7 %8 %9
