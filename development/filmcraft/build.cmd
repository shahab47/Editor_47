@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply-and-build.ps1" %*
exit /b %ERRORLEVEL%
