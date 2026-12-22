@echo off
title Mike Reel Dashboard
cd /d "%~dp0"
python -m reel dashboard
if errorlevel 1 pause
