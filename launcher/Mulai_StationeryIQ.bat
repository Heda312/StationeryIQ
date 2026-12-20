@echo off
chcp 65001 >nul
title StationeryIQ - Toko Anugerah Server
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_stationeryiq.ps1"
if errorlevel 1 (
    echo.
    echo [ERROR] Aplikasi berhenti dengan kesalahan. Tekan tombol apa saja untuk menutup jendela ini...
    pause >nul
)
