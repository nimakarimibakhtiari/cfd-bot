@echo off
rem Asks you to type the loss you accept. Practice has to have run first.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0isa.ps1" unlock
pause
