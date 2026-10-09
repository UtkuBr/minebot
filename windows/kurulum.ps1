# MineBot ilk kurulum (Windows 10/11)
# Taşınabilir Python 3.12'yi, kütüphaneleri ve yerel arama modelini bu klasöre indirir.
# Bilgisayara hiçbir şey kurmaz; klasör silinince her şey silinir.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root 'python'
$marker = Join-Path $py '.kurulum_tamam'

function Step($text) { Write-Host "`n>> $text" -ForegroundColor Cyan }

try {
    Write-Host '============================================================'
    Write-Host ' MineBot ilk kurulum - yalnizca bir kez yapilir (10-20 dk)'
    Write-Host ' Yaklasik 3 GB indirilecek. Internet baglantisi gerekir.'
    Write-Host '============================================================'

    if (-not (Test-Path (Join-Path $py 'python.exe'))) {
        Step '1/4 Tasinabilir Python 3.12 indiriliyor...'
        New-Item -ItemType Directory -Force $py | Out-Null
        $zip = Join-Path $env:TEMP 'minebot_python.zip'
        Invoke-WebRequest 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile $zip
        Expand-Archive $zip $py -Force
        Remove-Item $zip
        # site-packages ve uygulama klasörü (..) Python yoluna eklenir
        Set-Content (Join-Path $py 'python312._pth') "python312.zip`r`n.`r`nLib\site-packages`r`n..`r`nimport site" -Encoding ascii
    }

    if (-not (Test-Path (Join-Path $py 'Lib\site-packages\pip'))) {
        Step '2/4 pip kuruluyor...'
        $getpip = Join-Path $env:TEMP 'minebot_get-pip.py'
        Invoke-WebRequest 'https://bootstrap.pypa.io/get-pip.py' -OutFile $getpip
        & (Join-Path $py 'python.exe') $getpip --no-warn-script-location
        if ($LASTEXITCODE -ne 0) { throw 'pip kurulamadi' }
        Remove-Item $getpip
    }

    Step '3/4 Kutuphaneler kuruluyor (streamlit, chromadb, groq...)...'
    & (Join-Path $py 'python.exe') -m pip install --no-warn-script-location --disable-pip-version-check -r (Join-Path $root 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'kutuphaneler kurulamadi' }

    Step '4/4 Yerel arama modeli indiriliyor (~2,2 GB, birkac dakika surebilir)...'
    $env:PYTHONUTF8 = '1'
    Push-Location $root
    & (Join-Path $py 'python.exe') -c "from src import embeddings; embeddings.health_check(); print('Model hazir:', embeddings.describe())"
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { throw 'arama modeli indirilemedi' }

    Set-Content $marker (Get-Date -Format s)
    Write-Host "`nKurulum tamamlandi." -ForegroundColor Green
    exit 0
}
catch {
    Write-Host "`nKURULUM HATASI: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Internet baglantisini kontrol edip MineBot.exe yi tekrar calistirin; kaldigi yerden devam eder.'
    exit 1
}
