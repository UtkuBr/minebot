@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Belgeler yeniden isleniyor. Once MineBot penceresini kapatin.
echo Klasorler: data\basvuru, data\staj_sureci, data\rapor
set PYTHONUTF8=1
python\python.exe -m src.ingest --reset
echo.
pause
