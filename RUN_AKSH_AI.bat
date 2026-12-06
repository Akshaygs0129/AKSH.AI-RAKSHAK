@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  py -m venv .venv
  if errorlevel 1 goto error
)
echo Installing required packages...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
echo.
echo Starting AKSH.AI MVP 0.5 at http://127.0.0.1:8000
start "AKSH.AI Dashboard" http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn aksh.api:app --host 127.0.0.1 --port 8000
pause
goto end
:error
echo Setup failed. Check that Python is installed and available as py.
pause
:end
endlocal
