@echo off
rem Metinden video uretir.  Kullanim:
rem   video_yap.bat metin.txt                 tam video (metin.mp4, metnin yanina)
rem   video_yap.bat metin.txt --extend 3      ayrica 3 saatlik uzun versiyon
rem   video_yap.bat metin.txt --plan-only     sadece plani ve tahmini sureyi goster
rem   video_yap.bat metin.txt --sections 1    sadece 1. bolumu dene
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
if "%~1"=="" (
    echo Kullanim: video_yap.bat metin.txt [ek ayarlar]
    exit /b 1
)
rem below-normal priority: the computer stays responsive while the video is being made
start "" /b /wait /belownormal python "%~dp0make_video.py" --script "%~f1" %2 %3 %4 %5 %6 %7 %8 %9
