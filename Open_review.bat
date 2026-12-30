@echo off
cd /d "%~dp0"
echo.
echo  The review screen is at http://127.0.0.1:8770
echo  Close this window to stop it.
echo.
start "" http://127.0.0.1:8770
.venv\Scripts\python -X utf8 -m clear_or_ask serve
