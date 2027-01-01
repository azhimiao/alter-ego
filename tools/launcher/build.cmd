@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "CSC=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%SystemRoot%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
    echo The .NET Framework C# compiler could not be found.
    exit /b 1
)
pushd "%~dp0" || exit /b 1
"%CSC%" /nologo /noconfig /codepage:65001 /optimize+ /warnaserror+ /platform:anycpu /target:winexe ^
  /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll ^
  /win32icon:rings.ico /win32manifest:app.manifest /resource:rings.png,Rings.png ^
  "/out:..\..\ALTER EGO.exe" Program.cs ManagedService.cs ChildJob.cs Surface.cs LauncherForm.cs
set "BUILD_RESULT=%ERRORLEVEL%"
popd
exit /b %BUILD_RESULT%
