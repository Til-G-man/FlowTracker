@echo off
rem Veroeffentlicht den aktuellen Stand als neue FlowTracker-Version (siehe release.ps1).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0release.ps1"
pause
