@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   LuLu 棱镜工作台 - 打包启动器 exe
echo ============================================
echo.

set PY=python
where python >nul 2>nul || (
  if exist "D:\002\sd-webui-forge-neo-v3.6.8\sd-webui-forge-neo-v3.6.8\system\python\python.exe" (
    set PY="D:\002\sd-webui-forge-neo-v3.6.8\sd-webui-forge-neo-v3.6.8\system\python\python.exe"
  ) else (
    echo 没找到 python，先装一个 3.10+ 再加进 PATH。
    pause & exit /b 1
  )
)

if not exist ".buildenv\Scripts\python.exe" (
  echo [1/4] 建干净的构建环境...
  %PY% -m venv .buildenv || (echo 建 venv 失败 & pause & exit /b 1)
)

echo [2/4] 装打包依赖（首次要几分钟）...
".buildenv\Scripts\python.exe" -m pip install -q -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple
".buildenv\Scripts\python.exe" -m pip install -q pyinstaller numpy pillow requests onnxruntime -i https://pypi.tuna.tsinghua.edu.cn/simple || (echo 装依赖失败 & pause & exit /b 1)

echo [3/4] 打包（约 30 秒）...
".buildenv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name "LuLu启动器" ^
  --contents-directory _launcher ^
  --collect-all onnxruntime --collect-all numpy --collect-all PIL ^
  --hidden-import requests --hidden-import tkinter.ttk --hidden-import tkinter.font ^
  --hidden-import tkinter.filedialog --collect-data certifi entry.py || (echo 打包失败 & pause & exit /b 1)

echo [4/4] 放到工作台目录...
xcopy /E /I /Y "dist\LuLu启动器\_launcher" "_launcher" >nul
copy /Y "dist\LuLu启动器\LuLu启动器.exe" "LuLu启动器.exe" >nul

echo.
echo 完成：LuLu启动器.exe 已放在当前目录，双击就能用。
pause