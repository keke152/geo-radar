@echo off
setlocal
chcp 65001 >nul
node "%~dp0connect.cjs" workbench
if errorlevel 1 pause
endlocal
