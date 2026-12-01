@echo off
call "%~dp0setup.cmd"
cd /d "%~dp0.."
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python
"%PY%" scripts\unblock.py %*
set RC=%ERRORLEVEL%
pause
exit /b %RC%
