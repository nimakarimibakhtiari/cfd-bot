@echo off
rem Stops the funded-account bot from starting again.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0funded.ps1" remove
pause
