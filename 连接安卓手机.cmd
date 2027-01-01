@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
"runtime\python\python.exe" -B -X utf8 -u "tools\android\host\phone_host.py"
set "PHONE_STATUS=%ERRORLEVEL%"
popd
if not "%PHONE_STATUS%"=="0" pause
exit /b %PHONE_STATUS%
