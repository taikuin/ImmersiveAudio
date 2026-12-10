@echo off
cd /d "%~dp0"
if exist "%LocalAppData%\Programs\Python\Python312\pythonw.exe" (
    start "" "%LocalAppData%\Programs\Python\Python312\pythonw.exe" launch_desktop.py
) else (
    start "" "C:\Program Files\Python312\pythonw.exe" launch_desktop.py
)