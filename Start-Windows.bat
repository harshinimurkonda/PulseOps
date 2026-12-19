@echo off
setlocal
cd /d "%~dp0"
title PulseOps - Local Dashboard
echo PulseOps - Preparing your dashboard
if exist ".venv\Scripts\python.exe" goto packages
py -3.12 -c "import sys; assert sys.maxsize > 2**32" >nul 2>&1
if not errorlevel 1 goto launcher
python -c "import sys; assert sys.version_info[:2] == (3,12) and sys.maxsize > 2**32" >nul 2>&1
if not errorlevel 1 goto direct
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" goto local
echo Python 3.12 is required. This setup can install it with Windows Package Manager.
where winget >nul 2>&1
if errorlevel 1 goto manual
choice /M "Install Python 3.12 for your Windows user account"
if errorlevel 1 if not errorlevel 2 goto install
goto end
:install
winget install --id Python.Python.3.12 --exact --source winget --scope user
if errorlevel 1 goto manual
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" goto local
:launcher
py -3.12 -m venv .venv || goto manual
goto packages
:local
"%LocalAppData%\Programs\Python\Python312\python.exe" -m venv .venv || goto manual
goto packages
:direct
python -m venv .venv || goto manual
:packages
if not exist ".venv\installed.txt" goto installpackages
fc /b requirements.txt .venv\installed.txt >nul
if not errorlevel 1 goto startapp
:installpackages
echo Installing project packages. The first launch may take a few minutes.
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || goto end
copy /y requirements.txt .venv\installed.txt >nul
:startapp
.venv\Scripts\python.exe launch.py
goto end
:manual
echo Install Python 3.12 64-bit from https://www.python.org/downloads/windows/ and run this file again.
:end
pause
