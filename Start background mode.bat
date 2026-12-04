@echo off
rem Background mode: the bot plays in its own Chrome window, you keep using the PC.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python autofish.py --background %*) else (py autofish.py --background %*)
if errorlevel 1 pause
