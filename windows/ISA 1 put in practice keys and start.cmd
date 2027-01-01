@echo off
rem Asks for the Trading 212 practice key and secret, checks them, and starts the bot in practice mode.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0isa.ps1" start
pause
