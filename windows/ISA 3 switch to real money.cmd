@echo off
rem Asks you to type the loss you accept, then for the real key and secret. Practice has to have bought both funds first.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0isa.ps1" unlock
pause
