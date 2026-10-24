@echo off
rem Yapay zeka gorsel uretimini hemen durdurur: ekran karti serbest kalir (oyun icin).
rem Uretilmis gorseller silinmez; video tekrar baslatilinca kaldigi yerden devam eder.
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | Where-Object { $_.CommandLine -like '*ComfyUI*main.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo Gorsel uretimi durduruldu, ekran karti serbest.
timeout /t 3 >nul
