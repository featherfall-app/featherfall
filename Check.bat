@echo off
rem Tests on this PC if everything works: window, ears, voice, screen. Costs nothing, saves no picture.
title Featherfall check
cd /d "%~dp0brain"
if exist "..\.venv\Scripts\python.exe" ("..\.venv\Scripts\python.exe" check_install.py %*) else (py check_install.py %*)
echo.
pause
