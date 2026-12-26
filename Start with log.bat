@echo off
rem Starts Featherfall with a window that shows what it hears and does. Good for finding problems.
title Featherfall
cd /d "%~dp0brain"
if exist "..\.venv\Scripts\python.exe" ("..\.venv\Scripts\python.exe" featherfall.py) else (py featherfall.py)
pause
