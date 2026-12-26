@echo off
title Featherfall
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install\install.ps1" -Remove
if defined FEATHERFALL_SETUP exit /b 0
echo.
pause
