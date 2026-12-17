@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "operation="
for %%A in (prepare check plan install test rollback verify) do if /I "%~1"=="%%A" set "operation=%%A"
if not defined operation (
    echo Usage: waze-6wa.cmd prepare^|check^|plan^|install^|test^|rollback^|verify
    exit /b 2
)
where wsl.exe >nul 2>&1 || (
    echo Install WSL with Ubuntu first. See docs\WAZE_6WA.md.
    exit /b 1
)
wsl.exe --cd "%~dp0." --exec /bin/sh ./tools/waze_6wa.sh %operation%
exit /b %errorlevel%
