@echo off
setlocal
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe" (
    "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe" "%~dp0horta.py"
    if errorlevel 1 pause
    exit /b
)
where py >nul 2>nul
if not errorlevel 1 (
    py -3 "%~dp0horta.py"
    if errorlevel 1 pause
    exit /b
)
echo Python 3 nao encontrado. Instale Python 3 com Tcl/Tk.
pause
