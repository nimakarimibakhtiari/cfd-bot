@echo off
rem Stops the ISA bot. It sells nothing.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0isa.ps1" remove
pause
