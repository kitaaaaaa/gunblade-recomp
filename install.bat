@echo off
rem One-click install: checks Python, finds and checks the Gunblade NY ROMs (gunblade.zip, MAME set), fetches the
rem compiler and SDL3 if needed (asks first) and builds gunblade.exe in this folder. Safe to run again.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\install.ps1"
pause
