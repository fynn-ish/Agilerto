@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 agilerto.py start %*
  goto done
)
where python >nul 2>nul
if %errorlevel%==0 (
  python agilerto.py start %*
  goto done
)
echo Python 3.11 or newer was not found. Run setup.bat first.
:done
pause
