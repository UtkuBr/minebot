@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo  MineBot - Belge veritabanini yeniden olusturma
echo  data\basvuru, data\staj_sureci, data\rapor klasorlerindeki
echo  tum PDF ve Excel dosyalari yeniden islenecek (1-3 dakika).
echo  Not: Bu islem sirasinda MineBot penceresini kapatin.
echo ============================================================
set PYTHONUTF8=1
set HF_HUB_OFFLINE=1
python\python.exe -m src.ingest --reset
echo.
pause
