@echo off
setlocal
rem Cinema Studio launcher. The work is done by start.ps1 in the same folder.
rem This file stays ASCII so cmd reads it the same on every code page; Korean messages come from start.ps1.
pushd "%~dp0" || (echo Cannot open the Cinema Studio folder. & pause & exit /b 1)
if not exist "start.ps1" (
  echo start.ps1 was not found next to Start.cmd.
  echo Extract the whole zip into one folder first, then run Start.cmd there.
  pause
  popd
  exit /b 1
)
where powershell.exe >nul 2>nul || (echo Windows PowerShell was not found. Open Studio.html directly to use the calculator without PC specs. & pause & popd & exit /b 1)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
if errorlevel 1 pause
popd
