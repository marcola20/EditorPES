@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0EditorPES.pyw"
) else (
    python "%~dp0EditorPES.pyw"
    if errorlevel 1 pause
)
