# -*- coding: utf-8 -*-
"""LuLu 棱镜工作台 —— exe 引导层。

exe 里只放这个薄壳：找到同目录的 launcher.py 就直接跑它。
界面代码在磁盘上，改界面、加按钮都不需要重新打包 exe，跟着更新走就行。
"""
from __future__ import annotations

import runpy
import sys
import traceback
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _alert(title: str, text: str):
    """windowed 模式下没有控制台，出错只能靠弹窗。"""
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror(title, text)
        r.destroy()
    except Exception:
        pass


def main():
    base = app_dir()
    target = base / "launcher.py"
    if not target.exists():
        _alert("找不到 launcher.py",
               f"没在下面这个目录里找到 launcher.py：\n\n{base}\n\n"
               "启动器要和 server.py / launcher.py 放在一起，整个文件夹一起拷。")
        return
    if str(base) not in sys.path:
        sys.path.insert(0, str(base))
    try:
        runpy.run_path(str(target), run_name="__main__")
    except SystemExit:
        raise
    except Exception:
        _alert("启动器没起来", traceback.format_exc()[-1500:])


if __name__ == "__main__":
    main()