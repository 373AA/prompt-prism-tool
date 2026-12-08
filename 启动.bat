@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY="D:\002\sd-webui-forge-neo-v3.6.8\sd-webui-forge-neo-v3.6.8\system\python\python.exe"
if not exist %PY% set PY=python
%PY% server.py --port 8792
pause
