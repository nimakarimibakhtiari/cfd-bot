@echo off
rem Runs the ISA bot every weekday at 10:05am UK time, in the mode set in config.toml.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0isa.ps1" install
pause
