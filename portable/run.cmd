@echo off
setlocal
set "ROOT=%~dp0.."
if not defined SUPERAI_DATABASE set "SUPERAI_DATABASE=%ROOT%\data\personal.db"
if not defined SUPERAI_PORT set "SUPERAI_PORT=8765"
if not exist "%ROOT%\data" mkdir "%ROOT%\data"
if not exist "%~dp0SuperAI.exe" (
  echo SuperAI.exe is missing. Extract the complete SuperAI portable package to the USB drive.
  pause
  exit /b 2
)
"%~dp0SuperAI.exe" --mode ui --database "%SUPERAI_DATABASE%" --host 127.0.0.1 --port "%SUPERAI_PORT%" --open-browser
endlocal
