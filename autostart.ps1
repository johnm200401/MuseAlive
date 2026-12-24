# 開機自動啟動小夥伴。有 MuseAlive.exe 就用它（縮在右下角），沒有才用 start.bat（視窗縮到最小）。
# 開啟：powershell -ExecutionPolicy Bypass -File autostart.ps1
# 取消：powershell -ExecutionPolicy Bypass -File autostart.ps1 -Off
param([switch]$Off)
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'MuseAlive.lnk'
if ($Off) {
    if (Test-Path $link) { Remove-Item $link }
    'autostart: off'
    exit
}
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$exe = Join-Path $PSScriptRoot 'MuseAlive.exe'
if (Test-Path $exe) { $s.TargetPath = $exe; $s.Arguments = '--autostart' }
else { $s.TargetPath = Join-Path $PSScriptRoot 'start.bat'; $s.Arguments = '' }
$s.WorkingDirectory = $PSScriptRoot
$s.WindowStyle = 7
$s.Save()
"autostart: on ($link)"
