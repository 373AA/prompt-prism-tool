@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 找 Python：本目录的 venv 优先，其次系统 PATH 里的
set "PY="
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if not defined PY if exist "%~dp0venv\Scripts\python.exe" set "PY=%~dp0venv\Scripts\python.exe"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo 没找到 Python 3.10+。装一个，或者直接双击 LuLu启动器.exe（不用装 Python）。
  pause
  exit /b 1
)

"%PY%" server.py
if errorlevel 1 pause