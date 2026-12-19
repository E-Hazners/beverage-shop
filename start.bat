@echo off
rem Starts AllCash on Windows: installs what is missing, adds demo data, opens both servers and the browser.
netstat -ano | findstr /r /c:":8000 .*LISTENING" >nul && goto :busy
cd /d "%~dp0backend"
if not exist .venv\Scripts\python.exe python -m venv .venv || goto :error
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt || goto :error
.venv\Scripts\python -m app.seed || goto :error
cd /d "%~dp0frontend"
if not exist node_modules call npm install || goto :error
start "AllCash backend" /d "%~dp0backend" .venv\Scripts\python -m uvicorn app.main:app
start "AllCash frontend" /d "%~dp0frontend" cmd /k npm run dev -- --open
echo AllCash is starting. Close the two new windows to stop it.
exit /b 0
:busy
echo Port 8000 is already in use, probably by an older copy of the shop. Close its window and try again.
pause
exit /b 1
:error
echo.
echo Setup failed. Check that Python 3.11+ and Node.js 20.19+ or 22.12+ are installed, then read the message above.
pause
exit /b 1
