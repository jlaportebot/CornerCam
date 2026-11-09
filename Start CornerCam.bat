@echo off
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw main.pyw & exit /b)
where pythonw >nul 2>nul && (start "" pythonw main.pyw & exit /b)
echo Python was not found. Install it from https://www.python.org/downloads/
echo Tip: use the CornerCam-Setup installer from the Releases page instead.
pause
