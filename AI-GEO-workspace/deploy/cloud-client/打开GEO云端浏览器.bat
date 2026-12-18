@echo off
setlocal
chcp 65001 >nul
node "%~dp0connect.cjs" viewer
if errorlevel 1 pause
endlocal
