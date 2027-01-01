@echo off
rem Runs the funded-account bot every weekday from 1:15pm UK time.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0funded.ps1" install
pause
