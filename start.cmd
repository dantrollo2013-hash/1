@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Catalog Bot

if not exist .venv\Scripts\python.exe (
    py -3.12 -m venv .venv
)

if not exist .venv\.ready (
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m playwright install chromium
    if not exist data\vpn_ext\manifest.json .venv\Scripts\python.exe scripts\crx_unpack.py
    type nul > .venv\.ready
)

:loop
.venv\Scripts\python.exe catalog_bot.py
set "code=%errorlevel%"
if not "%code%"=="0" (
    echo.
    echo Bot stopped with code %code%. Restart in 10 seconds.
    timeout /t 10 /nobreak >nul
    goto loop
)
pause