@echo off
setlocal
cd /d "%~dp0"
py -3 -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1
if not errorlevel 1 (
 py -3 start.py
 goto done
)
python -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1
if not errorlevel 1 (
 python start.py
 goto done
)
echo Please install Python 3.10 or later from https://www.python.org/downloads/windows/
echo Select Add python.exe to PATH. Then reopen Start.cmd.
:done
pause
