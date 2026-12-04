@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 agilerto.py setup %*
  goto done
)
where python >nul 2>nul
if %errorlevel%==0 (
  python agilerto.py setup %*
  goto done
)
echo Python 3.11 or newer was not found.
echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then run this again.
:done
pause
