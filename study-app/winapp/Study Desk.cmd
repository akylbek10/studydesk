@echo off
rem Study Desk for Windows: double-click to install or open Study Desk (it runs study-app\winapp\setup.ps1).
title Study Desk
if not exist "%~dp0study-app\winapp\setup.ps1" (
  echo Unzip the whole Study Desk folder first ^(right-click the zip, Extract All^), then open Study Desk from there.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0study-app\winapp\setup.ps1"
if not "%errorlevel%"=="0" pause
