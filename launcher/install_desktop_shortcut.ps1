# Membuat shortcut 1-klik "StationeryIQ.lnk" di Desktop Windows pengguna saat ini.
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$LauncherDir = $PSScriptRoot
$RepoRoot = (Resolve-Path (Join-Path $LauncherDir "..")).Path
$TargetBat = Join-Path $LauncherDir "Mulai_StationeryIQ.bat"
$IconPath = Join-Path $LauncherDir "stationeryiq.ico"
$DesktopDir = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopDir "StationeryIQ.lnk"

if (-not (Test-Path $TargetBat)) {
    Write-Host "[ERROR] File launcher tidak ditemukan: $TargetBat" -ForegroundColor Red
    exit 1
}

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $TargetBat
$Shortcut.WorkingDirectory = $RepoRoot
$Shortcut.Description = "Jalankan Dashboard StationeryIQ (Toko Anugerah)"
$Shortcut.WindowStyle = 1
if (Test-Path $IconPath) {
    $Shortcut.IconLocation = "$IconPath,0"
} else {
    $Shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,220"
}
$Shortcut.Save()

Write-Host "[OK] Shortcut Desktop berhasil dibuat!" -ForegroundColor Green
Write-Host "     Lokasi : $ShortcutPath" -ForegroundColor White
Write-Host "     Target : $TargetBat" -ForegroundColor Gray
Write-Host ""
Write-Host "Klik dua kali ikon 'StationeryIQ' di Desktop untuk menyalakan aplikasi." -ForegroundColor Cyan
