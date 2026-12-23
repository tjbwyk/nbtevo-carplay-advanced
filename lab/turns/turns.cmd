@echo off
setlocal EnableExtensions DisableDelayedExpansion
where py.exe >nul 2>&1
if errorlevel 1 goto python
py.exe -3 -I -B "%~dp0turns.py" %*
exit /b %errorlevel%
:python
python.exe -I -B "%~dp0turns.py" %*
exit /b %errorlevel%
