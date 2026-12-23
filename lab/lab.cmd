@echo off
setlocal EnableExtensions DisableDelayedExpansion
where wsl.exe >nul 2>&1 || (
    echo WSL with Ubuntu and Python 3 is required.
    exit /b 1
)
wsl.exe --cd "%~dp0." --exec /usr/bin/python3 -I -B ./lab.py %*
exit /b %errorlevel%
