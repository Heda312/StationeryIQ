# Launcher 1-Klik StationeryIQ (Toko Anugerah) — Windows Localhost + Wi-Fi LAN
# Menyiapkan Ollama + auto-pull qwen3-embedding:0.6b, menjalankan FastAPI (0.0.0.0:8002),
# menampilkan alamat PC Kasir & HP/Tablet Wi-Fi, dan membuka browser otomatis.

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Host.UI.RawUI.WindowTitle = "StationeryIQ - Server Toko Anugerah"

$AppPort = 8002
$EmbeddingModel = "qwen3-embedding:0.6b"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BackendDir = Join-Path $RepoRoot "backend"
$EnvFile = Join-Path $BackendDir ".env"
$VenvPython = Join-Path $RepoRoot "env\Scripts\python.exe"
$VenvUvicorn = Join-Path $RepoRoot "env\Scripts\uvicorn.exe"
$HealthUrl = "http://127.0.0.1:$AppPort/health"

function Write-Banner {
    Clear-Host
    Write-Host "==============================================================" -ForegroundColor Cyan
    Write-Host "   StationeryIQ  |  Dashboard Inventaris & Asisten AI" -ForegroundColor White
    Write-Host "   Toko Anugerah - Mode Lokal (PC Kasir + HP/Tablet Wi-Fi)" -ForegroundColor Gray
    Write-Host "==============================================================" -ForegroundColor Cyan
    Write-Host ""
}

function Get-LanIpAddress {
    try {
        $configs = Get-NetIPConfiguration -ErrorAction Stop | Where-Object {
            $_.IPv4DefaultGateway -ne $null -and
            $_.NetAdapter.Status -eq "Up" -and
            $_.InterfaceAlias -notmatch "Loopback|vEthernet|WSL|Hyper-V|Docker|VirtualBox|VMware"
        }
        foreach ($cfg in $configs) {
            foreach ($ip in $cfg.IPv4Address) {
                $addr = $ip.IPAddress
                if ($addr -and $addr -notmatch "^(127\.|169\.254\.)") {
                    return $addr
                }
            }
        }
    } catch {}

    try {
        $addrs = [System.Net.Dns]::GetHostAddresses([System.Net.Dns]::GetHostName()) |
            Where-Object { $_.AddressFamily -eq "InterNetwork" } |
            ForEach-Object { $_.IPAddressToString } |
            Where-Object { $_ -notmatch "^(127\.|169\.254\.)" }
        if ($addrs) { return ($addrs | Select-Object -First 1) }
    } catch {}

    return $null
}

function Test-HttpOk {
    param([string]$Url, [int]$TimeoutSec = 2)
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSec -ErrorAction Stop
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 300)
    } catch {
        return $false
    }
}

function Get-OllamaBaseUrlFromEnv {
    $defaultUrl = "http://127.0.0.1:11434"
    if (-not (Test-Path $EnvFile)) { return $defaultUrl }
    $line = Get-Content $EnvFile -ErrorAction SilentlyContinue |
        Where-Object { $_ -match "^\s*OLLAMA_BASE_URL\s*=" } |
        Select-Object -First 1
    if (-not $line) { return $defaultUrl }
    $val = ($line -split "=", 2)[1].Trim().Trim('"').Trim("'")
    if (-not $val) { return $defaultUrl }
    # Hapus akhiran /v1 agar menjadi root API Ollama
    $val = $val -replace "/v1/?$", ""
    return $val.TrimEnd("/")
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

function Test-OllamaModelInstalled {
    param([string]$BaseUrl, [string]$ModelName)
    try {
        $tags = Invoke-RestMethod -Uri "$BaseUrl/api/tags" -TimeoutSec 4 -ErrorAction Stop
        if ($tags -and $tags.models) {
            foreach ($m in $tags.models) {
                $name = [string]$m.name
                if ($name -eq $ModelName -or $name -eq "${ModelName}:latest" -or $name.StartsWith($ModelName)) {
                    return $true
                }
            }
        }
    } catch {}
    return $false
}

function Show-AccessUrls {
    param([string]$LanIp)
    Write-Host ""
    Write-Host "--------------------------------------------------------------" -ForegroundColor DarkGray
    Write-Host "  PC Kasir (Lokal)     : " -NoNewline -ForegroundColor Gray
    Write-Host "http://127.0.0.1:$AppPort" -ForegroundColor Green
    if ($LanIp) {
        Write-Host "  HP / Tablet (Wi-Fi)  : " -NoNewline -ForegroundColor Gray
        Write-Host "http://${LanIp}:$AppPort" -ForegroundColor Green
        Write-Host ""
        Write-Host "  * Buka alamat HP/Tablet di atas dari perangkat yang" -ForegroundColor DarkYellow
        Write-Host "    terhubung ke Wi-Fi toko yang sama." -ForegroundColor DarkYellow
        Write-Host "  * Jika HP belum bisa membuka, izinkan port $AppPort" -ForegroundColor DarkYellow
        Write-Host "    (Private Network) di Windows Firewall." -ForegroundColor DarkYellow
    } else {
        Write-Host "  HP / Tablet (Wi-Fi)  : (IP jaringan tidak terdeteksi)" -ForegroundColor DarkGray
    }
    Write-Host "--------------------------------------------------------------" -ForegroundColor DarkGray
    Write-Host ""
}

# =============================================================================
# MAIN
# =============================================================================
Write-Banner

$LanIp = Get-LanIpAddress

# 1. Jika server StationeryIQ sudah aktif di port 8002, cukup buka browser!
if (Test-HttpOk -Url $HealthUrl -TimeoutSec 2) {
    Write-Host "[OK] Server StationeryIQ sudah berjalan di port $AppPort." -ForegroundColor Green
    Show-AccessUrls -LanIp $LanIp
    Write-Host "[OK] Membuka dashboard di browser..." -ForegroundColor Cyan
    Start-Process "http://127.0.0.1:$AppPort"
    Start-Sleep -Seconds 3
    exit 0
}

# 2. Pastikan environment Python (env\) tersedia
if (-not (Test-Path $VenvPython) -or -not (Test-Path $VenvUvicorn)) {
    Write-Host "[ERROR] Virtual environment Python tidak ditemukan di:" -ForegroundColor Red
    Write-Host "        $RepoRoot\env" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Cara menyiapkan sekali saja:" -ForegroundColor White
    Write-Host "  1. Buka terminal di folder: $RepoRoot" -ForegroundColor Gray
    Write-Host "  2. Jalankan: python -m venv env" -ForegroundColor Gray
    Write-Host "  3. Jalankan: env\Scripts\pip install -r backend\requirements.txt" -ForegroundColor Gray
    exit 1
}

# 3. Cek backend\.env (peringatan ringan jika belum ada)
if (-not (Test-Path $EnvFile)) {
    Write-Host "[PERINGATAN] File backend\.env belum ditemukan!" -ForegroundColor Yellow
    Write-Host "             Aplikasi akan berjalan di MODE MOCK (data contoh)." -ForegroundColor Yellow
    Write-Host "             Salin backend\.env.example menjadi backend\.env untuk koneksi Supabase." -ForegroundColor Gray
    Write-Host ""
}

# 4. Wajibkan Ollama & auto-pull model embedding qwen3-embedding:0.6b
$OllamaBaseUrl = Get-OllamaBaseUrlFromEnv
$OllamaHost = ([System.Uri]$OllamaBaseUrl).Host.ToLower()
$IsLocalOllama = $OllamaHost -in @("127.0.0.1", "localhost", "0.0.0.0")

Write-Host "[1/3] Memeriksa layanan Ollama ($OllamaBaseUrl)..." -ForegroundColor Cyan

if ($IsLocalOllama) {
    $OllamaExe = Find-OllamaExe
    if (-not $OllamaExe) {
        Write-Host ""
        Write-Host "[ERROR] Ollama belum terpasang di komputer ini!" -ForegroundColor Red
        Write-Host "        Ollama WAJIB dipasang agar pencarian pintar & Asisten AI berjalan." -ForegroundColor Yellow
        Write-Host ""
        Write-Host "Silakan unduh & install dari: https://ollama.com/download" -ForegroundColor White
        $ans = Read-Host "Buka halaman unduh Ollama sekarang? (Y/T)"
        if ($ans -match "^[Yy]") {
            Start-Process "https://ollama.com/download"
        }
        exit 1
    }

    if (-not (Test-HttpOk -Url "$OllamaBaseUrl/api/tags" -TimeoutSec 2)) {
        Write-Host "      Ollama belum berjalan. Menyalakan layanan Ollama di latar belakang..." -ForegroundColor Yellow
        $env:OLLAMA_KEEP_ALIVE = "10m"
        Start-Process -FilePath $OllamaExe -ArgumentList "serve" -WindowStyle Hidden | Out-Null

        $ready = $false
        for ($i = 1; $i -le 30; $i++) {
            Start-Sleep -Seconds 1
            if (Test-HttpOk -Url "$OllamaBaseUrl/api/tags" -TimeoutSec 2) {
                $ready = $true
                break
            }
            Write-Host "      Menunggu Ollama siap... ($i/30 dtk)" -ForegroundColor DarkGray
        }
        if (-not $ready) {
            Write-Host "[ERROR] Layanan Ollama tidak merespons setelah 30 detik." -ForegroundColor Red
            Write-Host "        Coba buka aplikasi Ollama dari Start Menu lalu jalankan ulang launcher ini." -ForegroundColor Yellow
            exit 1
        }
    }
    Write-Host "      [OK] Ollama aktif." -ForegroundColor Green

    Write-Host "[2/3] Memastikan model embedding '$EmbeddingModel' tersedia..." -ForegroundColor Cyan
    if (-not (Test-OllamaModelInstalled -BaseUrl $OllamaBaseUrl -ModelName $EmbeddingModel)) {
        Write-Host "      Model belum ada. Mengunduh '$EmbeddingModel' (hanya sekali saat pertama kali jalan)..." -ForegroundColor Yellow
        Write-Host ""
        & $OllamaExe pull $EmbeddingModel
        if ($LASTEXITCODE -ne 0) {
            Write-Host ""
            Write-Host "[ERROR] Gagal mengunduh model '$EmbeddingModel'. Periksa koneksi internet lalu coba lagi." -ForegroundColor Red
            exit 1
        }
        Write-Host ""
    }
    Write-Host "      [OK] Model '$EmbeddingModel' siap digunakan." -ForegroundColor Green
} else {
    # Ollama berada di server/tunnel lain sesuai OLLAMA_BASE_URL di backend/.env
    if (Test-HttpOk -Url "$OllamaBaseUrl/api/tags" -TimeoutSec 4) {
        Write-Host "      [OK] Terhubung ke Ollama remote ($OllamaBaseUrl)." -ForegroundColor Green
    } else {
        Write-Host "[ERROR] Tidak bisa terhubung ke Ollama remote di: $OllamaBaseUrl" -ForegroundColor Red
        Write-Host "        Periksa koneksi atau ubah OLLAMA_BASE_URL di backend\.env." -ForegroundColor Yellow
        exit 1
    }
    Write-Host "[2/3] Pemeriksaan model lokal dilewati (menggunakan endpoint remote)." -ForegroundColor Gray
}

# 5. Jalankan FastAPI (bind 0.0.0.0:8002 agar bisa diakses dari PC kasir & HP di Wi-Fi toko)
Write-Host "[3/3] Menjalankan server StationeryIQ..." -ForegroundColor Cyan
Show-AccessUrls -LanIp $LanIp
Write-Host "  Browser akan terbuka otomatis setelah server siap..." -ForegroundColor Cyan
Write-Host "  Jangan tutup jendela ini selama toko buka." -ForegroundColor Yellow
Write-Host "  Tekan Ctrl+C untuk mematikan server." -ForegroundColor Gray
Write-Host ""

# Helper latar belakang: tunggu /health HTTP 200 lalu buka browser otomatis
$openCmd = @"
for (`$i = 0; `$i -lt 45; `$i++) {
    try {
        `$r = Invoke-WebRequest -Uri '$HealthUrl' -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
        if (`$r.StatusCode -eq 200) {
            Start-Process 'http://127.0.0.1:$AppPort'
            break
        }
    } catch {}
    Start-Sleep -Milliseconds 700
}
"@
Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoProfile", "-WindowStyle", "Hidden", "-Command", $openCmd) | Out-Null

Push-Location $BackendDir
try {
    & $VenvUvicorn main:app --host 0.0.0.0 --port $AppPort
    $exitCode = $LASTEXITCODE
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Server StationeryIQ telah dihentikan." -ForegroundColor Yellow
if ($exitCode -ne 0 -and $exitCode -ne -1073741510 -and $exitCode -ne 130) {
    exit $exitCode
}
exit 0
