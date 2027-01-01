@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
"runtime\python\python.exe" -B -u "apps\api\launch.py"
if errorlevel 1 pause
endlocal
