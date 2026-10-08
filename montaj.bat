@echo off
rem Kayitli ses + secilen klipler + muzik ile videoyu yapar (arama ve onay sayfasi yok).
rem   montaj.bat metin.txt [ek ayarlar]
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
if "%~1"=="" (
    echo Kullanim: montaj.bat metin.txt [ek ayarlar]
    exit /b 1
)
rem below-normal priority: the computer stays responsive
start "" /b /wait /belownormal python "%~dp0make_video.py" --script "%~f1" --stage assemble %2 %3 %4 %5 %6 %7 %8 %9
