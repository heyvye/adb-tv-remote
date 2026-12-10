@echo off
title ADB TV Remote
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo.
    echo   Python not found. Please install Python 3.8+ first.
    echo   https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

%PY% "%~dp0tv_remote.py" %*

echo.
echo Server stopped.
pause