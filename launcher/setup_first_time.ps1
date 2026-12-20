# Setup Pertama Kali StationeryIQ (Windows) — 1-Klik Setelah Download ZIP / Clone
# Mengecek Python & Ollama, membuat venv env\, install dependensi, menyiapkan backend\.env,
# opsional membuka Firewall LAN port 8002, dan memasang shortcut Desktop "StationeryIQ".

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Host.UI.RawUI.WindowTitle = "StationeryIQ - Setup Pertama Kali"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BackendDir = Join-Path $RepoRoot "backend"
$ReqFile = Join-Path $BackendDir "requirements.txt"
$EnvExample = Join-Path $BackendDir ".env.example"
$EnvFile = Join-Path $BackendDir ".env"
$VenvDir = Join-Path $RepoRoot "env"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$VenvPip = Join-Path $VenvDir "Scripts\pip.exe"
$ShortcutScript = Join-Path $PSScriptRoot "install_desktop_shortcut.ps1"
$StartBat = Join-Path $PSScriptRoot "Mulai_StationeryIQ.bat"

Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "   StationeryIQ  |  Setup Pertama Kali (Toko Anugerah)" -ForegroundColor White
Write-Host "   Lokasi folder: $RepoRoot" -ForegroundColor Gray
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host ""

function Find-PythonExe {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) {
        try {
            $ver = & $py.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ver -match "^3\.1[1-9]|^3\.[2-9]") {
                return @{ Path = $py.Source; Version = $ver }
            }
        } catch {}
    }
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        try {
            $ver = & $pyLauncher.Source -3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            $exe = & $pyLauncher.Source -3 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $exe -and ($ver -match "^3\.1[1-9]|^3\.[2-9]")) {
                return @{ Path = $exe; Version = $ver }
            }
        } catch {}
    }
    return $null
}

function Find-OllamaExe {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"),
        (Join-Path $env:ProgramFiles "Ollama\ollama.exe")
    )
    foreach ($c in $candidates) {
        if ($c -and (Test-Path $c)) { return $c }
    }
    return $null
}

# 1. Cek Python 3.11+
Write-Host "[1/5] Memeriksa Python 3.11+..." -ForegroundColor Cyan
$pyInfo = Find-PythonExe
if (-not $pyInfo) {
    Write-Host "[ERROR] Python 3.11+ belum terpasang atau belum masuk PATH!" -ForegroundColor Red
    Write-Host "        Unduh dari: https://www.python.org/downloads/" -ForegroundColor Yellow
    Write-Host "        PENTING: Saat install, CENTANG 'Add python.exe to PATH'." -ForegroundColor Yellow
    $ans = Read-Host "Buka halaman unduh Python sekarang? (Y/T)"
    if ($ans -match "^[Yy]") { Start-Process "https://www.python.org/downloads/" }
    exit 1
}
Write-Host "      [OK] Python $($pyInfo.Version) ditemukan ($($pyInfo.Path))." -ForegroundColor Green

# 2. Cek Ollama
Write-Host "[2/5] Memeriksa Ollama..." -ForegroundColor Cyan
$ollamaExe = Find-OllamaExe
if (-not $ollamaExe) {
    Write-Host "[PERINGATAN] Ollama belum terpasang di komputer ini!" -ForegroundColor Yellow
    Write-Host "             Ollama WAJIB dipasang agar pencarian pintar & Asisten AI berjalan." -ForegroundColor Yellow
    Write-Host "             Unduh dari: https://ollama.com/download" -ForegroundColor White
    $ans = Read-Host "Buka halaman unduh Ollama sekarang? (Y/T)"
    if ($ans -match "^[Yy]") { Start-Process "https://ollama.com/download" }
    Write-Host "      (Setup akan tetap dilanjutkan; install Ollama sebelum membuka ikon StationeryIQ.)" -ForegroundColor Gray
} else {
    Write-Host "      [OK] Ollama ditemukan ($ollamaExe)." -ForegroundColor Green
}

# 3. Buat virtual environment & install dependensi
Write-Host "[3/5] Menyiapkan environment Python & dependensi (butuh internet)..." -ForegroundColor Cyan
if (-not (Test-Path $VenvPython)) {
    Write-Host "      Membuat virtual environment 'env'..." -ForegroundColor Gray
    & $pyInfo.Path -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Gagal membuat virtual environment 'env'." -ForegroundColor Red
        exit 1
    }
}
Write-Host "      Memasang paket dari backend\requirements.txt..." -ForegroundColor Gray
& $VenvPip install --upgrade pip --quiet
& $VenvPip install -r $ReqFile
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Gagal memasang dependensi Python. Periksa koneksi internet lalu coba lagi." -ForegroundColor Red
    exit 1
}
Write-Host "      [OK] Dependensi Python siap." -ForegroundColor Green

# 4. Siapkan backend\.env
Write-Host "[4/5] Memeriksa file konfigurasi backend\.env..." -ForegroundColor Cyan
if (-not (Test-Path $EnvFile)) {
    if (Test-Path $EnvExample) {
        Copy-Item -Path $EnvExample -Destination $EnvFile
        Write-Host "      [OK] backend\.env dibuat dari .env.example." -ForegroundColor Green
        Write-Host "      Silakan isi SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, BYOK_BASE_URL," -ForegroundColor Yellow
        Write-Host "      BYOK_API_KEY, dan ADMIN_PIN (kosongkan Supabase jika ingin mode data contoh)." -ForegroundColor Yellow
        $editAns = Read-Host "Buka backend\.env di Notepad sekarang? (Y/T)"
        if ($editAns -match "^[Yy]") { Start-Process notepad.exe $EnvFile }
    } else {
        Write-Host "[PERINGATAN] backend\.env.example tidak ditemukan." -ForegroundColor Yellow
    }
} else {
    Write-Host "      [OK] backend\.env sudah ada (tidak ditimpa)." -ForegroundColor Green
}

# 5. Pasang shortcut Desktop
Write-Host "[5/5] Memasang shortcut Desktop 'StationeryIQ'..." -ForegroundColor Cyan
& $ShortcutScript
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Gagal membuat shortcut Desktop." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "==============================================================" -ForegroundColor Green
Write-Host "   SETUP SELESAI!" -ForegroundColor White
Write-Host "==============================================================" -ForegroundColor Green
Write-Host ""
Write-Host "Catatan Wi-Fi Toko (opsional jika HP/tablet mau ikut membuka):" -ForegroundColor Yellow
Write-Host "  Jalankan PowerShell 'as Administrator', lalu paste perintah ini:" -ForegroundColor Gray
Write-Host '  New-NetFirewallRule -DisplayName "StationeryIQ LAN (8002)" -Direction Inbound -Protocol TCP -LocalPort 8002 -Action Allow -Profile Private' -ForegroundColor White
Write-Host ""

$startAns = Read-Host "Jalankan StationeryIQ sekarang? (Y/T)"
if ($startAns -match "^[Yy]") {
    Start-Process -FilePath $StartBat -WorkingDirectory $RepoRoot
}
