@echo off
rem Looks at your Trading 212 account and says whether the ISA bot is ready. Never trades.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0isa.ps1" check
pause
