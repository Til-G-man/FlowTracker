@echo off
rem Startet FlowTracker im TESTMODUS mit eigenem Datenordner.
rem Beim ersten Start werden deine echten Daten dorthin KOPIERT (die echten bleiben unberuehrt).
rem Zuruecksetzen: Ordner %APPDATA%\FlowTracker-Test loeschen.
cd /d "%~dp0"
set "FLOWTRACKER_DATEN=%APPDATA%\FlowTracker-Test"
where py >nul 2>nul
if %errorlevel%==0 (py -3 main.py) else (python main.py)
if errorlevel 1 pause
