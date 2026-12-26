@echo off
title Featherfall gets its parts. This takes 5 to 15 minutes
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install\install.ps1" %*
if errorlevel 1 (
  echo.
  echo That did not work. The red text above says why.
  echo.
  if not "%FEATHERFALL_SETUP%"=="silent" pause
  exit /b 1
)
if defined FEATHERFALL_SETUP exit /b 0
echo.
pause
