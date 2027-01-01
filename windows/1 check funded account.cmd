@echo off
rem Looks at your MetaTrader 5 account and says whether the funded-account bot is ready. Never trades.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0funded.ps1" check
pause
