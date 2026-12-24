# MineBot.exe ve tek dosyalık MineBot-Kurulum.exe dosyalarını derler (Windows'un kendi C# derleyicisiyle).
# Kurulum exe'si git'teki son kaydı (HEAD) içine alır; önce değişiklikleri commit edin.
#   windows\derle.ps1            yalnızca MineBot.exe
#   windows\derle.ps1 -Kurulum   dist\MineBot-Kurulum.exe
param([switch]$Kurulum)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$common = @('-nologo', '-target:exe', "-win32icon:$PSScriptRoot\minebot.ico", '-r:System.Windows.Forms.dll', '-r:Microsoft.CSharp.dll',
    '-r:System.IO.Compression.dll', '-r:System.IO.Compression.FileSystem.dll')

if ($Kurulum) {
    New-Item -ItemType Directory -Force "$root\dist" | Out-Null
    git -C $root archive --format=zip -o "$root\dist\paket.zip" HEAD
    if ($LASTEXITCODE -ne 0) { throw 'paket hazirlanamadi' }
    & $csc @common "-resource:$root\dist\paket.zip,paket.zip" "-out:$root\dist\MineBot-Kurulum.exe" "$PSScriptRoot\MineBot.cs"
} else {
    & $csc @common "-out:$root\MineBot.exe" "$PSScriptRoot\MineBot.cs"
}
if ($LASTEXITCODE -ne 0) { throw 'derleme basarisiz' }
