@echo off
cd /d "%~dp0"
python -c "import sys; sys.exit(0 if sys.version_info[:2] in [(3,11),(3,12),(3,13)] else 1)" >nul 2>nul
if not errorlevel 1 goto usepython
for %%V in (3.13 3.12 3.11) do (
  py -%%V -c "import sys" >nul 2>nul
  if not errorlevel 1 (
    py -%%V start.py %*
    goto finish
  )
)
echo No supported Python found. Install Python 3.11, 3.12 or 3.13.
echo If using Conda, activate your environment and run: python start.py
goto finish
:usepython
python start.py %*
:finish
pause
