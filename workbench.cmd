@echo off
cd /d "%~dp0"
set "PYTHONPATH=%CD%\runs\platform-deps"
python -X utf8 -m evalhub --open
if errorlevel 1 pause
