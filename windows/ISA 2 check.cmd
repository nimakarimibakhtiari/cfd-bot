@echo off
rem Looks at your Trading 212 account and says how the ISA bot is doing. Never trades.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0isa.ps1" check
pause
