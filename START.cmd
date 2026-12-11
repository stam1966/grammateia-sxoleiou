@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "runtime\pythonw.exe" (
  echo Λείπει ο φάκελος runtime. Εγκαταστήστε την εφαρμογή με το Setup.
  pause
  exit /b 1
)
start "" "runtime\pythonw.exe" -X utf8 "src\server.py"
exit /b 0
