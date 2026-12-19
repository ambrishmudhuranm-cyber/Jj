@echo off
cd /d "%~dp0"
set "PYTHON=C:\Users\PC\AppData\Local\Programs\Python\Python312\python.exe"
if exist "%PYTHON%" (
  "%PYTHON%" server.py
) else (
  python server.py
  if errorlevel 1 py server.py
)
