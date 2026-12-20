@echo off
chcp 65001 >nul
title StationeryIQ - Setup Pertama Kali
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_first_time.ps1"
echo.
pause
