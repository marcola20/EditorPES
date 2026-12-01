@echo off
cd /d "%~dp0"
rem Pacote da release: usa o Python que vem junto (pasta python). Senao, o Python instalado no PC.
if exist "%~dp0python\pythonw.exe" (
    start "" "%~dp0python\pythonw.exe" "%~dp0EditorPES.pyw"
    exit /b
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0EditorPES.pyw"
) else (
    python "%~dp0EditorPES.pyw"
    if errorlevel 1 pause
)
