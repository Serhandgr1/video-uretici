@echo off
rem Sadece fon muzigi: videolar\<ad>\muzik\muzik.m4a (bu klasore kendi muzigini de koyabilirsin).
rem   muzik_yap.bat metin.txt [ek ayarlar]
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
if "%~1"=="" (
    echo Kullanim: muzik_yap.bat metin.txt [ek ayarlar]
    exit /b 1
)
rem below-normal priority: the computer stays responsive
start "" /b /wait /belownormal python "%~dp0make_video.py" --script "%~f1" --stage music %2 %3 %4 %5 %6 %7 %8 %9
