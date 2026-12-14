@echo off
rem Normal mode: the bot reads the screen and uses your keyboard and mouse in your own Chrome.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python autofish.py --normal %*) else (py autofish.py --normal %*)
if errorlevel 1 pause
