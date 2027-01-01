@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
where.exe pwsh.exe >nul 2>nul
if errorlevel 1 (
 powershell.exe -NoProfile -File "%~dp0scripts\prepare-windows.ps1"
) else (
 pwsh.exe -NoProfile -File "%~dp0scripts\prepare-windows.ps1"
)
if errorlevel 1 (
 echo.
 echo Setup stopped. See README.md for requirements and troubleshooting.
 pause
 exit /b 1
)
start "" "%~dp0ALTER EGO.exe"
