@echo off
setlocal
cd /d "%~dp0"
set POS_KIOSK_MODE=1
start "CK POS Server" /min cmd /c "set POS_KIOSK_MODE=1 && python run_prod.py"
timeout /t 3 /nobreak >nul
set "POS_URL=http://127.0.0.1:5000/"
set "CHROME="
for %%P in ("%ProgramFiles%\Google\Chrome\Application\chrome.exe" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" "%LocalAppData%\Google\Chrome\Application\chrome.exe") do if exist %%~P set "CHROME=%%~P"
if defined CHROME (
  start "CK POS Kiosk" "%CHROME%" --kiosk-printing --new-window "%POS_URL%"
  exit /b
)
set "EDGE="
for %%P in ("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe") do if exist %%~P set "EDGE=%%~P"
if defined EDGE (
  start "CK POS Kiosk" "%EDGE%" --kiosk-printing --new-window "%POS_URL%"
  exit /b
)
echo Chrome or Edge not found. Please install one and retry.
pause
