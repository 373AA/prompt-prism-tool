# -*- coding: utf-8 -*-
"""LuLu 棱镜工作台 —— 启动器。

双击即用：窗口里起本地服务、开页面、检查/拉取 GitHub 更新。
业务代码（server.py / core / web / rules）仍放在 exe 旁边，更新时整目录覆盖，
config.json、models、taggers、bin、logs、runtime 这些用户数据不动。
"""
from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import traceback
import urllib.request
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

BG = "#14171c"
BG2 = "#1b1f26"
FG = "#e6e9ef"
DIM = "#8b93a1"
OK = "#5ec8a0"
WARN = "#e0b050"
BAD = "#e06c75"
ACC = "#6aa6ff"

FONT = ("Microsoft YaHei UI", 10)
FONT_B = ("Microsoft YaHei UI", 10, "bold")
FONT_T = ("Microsoft YaHei UI", 15, "bold")
FONT_M = ("Consolas", 9)


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP = app_dir()


def _load_updater():
    """跟 server.py 一样从磁盘加载，保证更新器自己也能被覆盖更新。"""
    p = APP / "updater.py"
    if p.exists():
        if str(APP) not in sys.path:
            sys.path.insert(0, str(APP))
        spec = importlib.util.spec_from_file_location("lulu_updater", str(p))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    import updater as m  # 打包内兜底
    return m


updater = _load_updater()


class LogStream:
    """server.py 里的 print 转到窗口日志里，否则 --noconsole 下 stdout 是 None 会炸。"""

    def __init__(self, sink):
        self.sink = sink

    def write(self, s):
        s = (s or "").rstrip()
        if s:
            self.sink(s)

    def flush(self):
        pass


class Launcher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.httpd = None
        self.thread = None
        self.url = ""
        self.mod = None
        self.busy = False
        self.last_check = None

        self.title("LuLu 棱镜工作台")
        self.configure(bg=BG)
        self.geometry("760x520")
        self.minsize(680, 440)
        try:
            self.iconbitmap(default="")
        except Exception:
            pass

        self._build()
        self._refresh_ver()
        sys.stdout = LogStream(self.log)
        sys.stderr = LogStream(self.log)

        self.log(f"启动器工作目录：{APP}")
        if not (APP / "server.py").exists():
            self.log("⚠ 这里没有 server.py，把启动器放到工作台目录里再用")
        threading.Thread(target=self._autostart, daemon=True).start()

    # ---------- 界面 ----------
    def _build(self):
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=18, pady=(16, 4))
        tk.Label(top, text="LuLu 棱镜", bg=BG, fg=FG, font=FONT_T).pack(side="left")
        tk.Label(top, text="工作台", bg=BG, fg=ACC, font=FONT_T).pack(side="left", padx=(6, 0))
        self.ver = tk.Label(top, text="", bg=BG2, fg=DIM, font=("Microsoft YaHei UI", 9),
                            padx=8, pady=2)
        self.ver.pack(side="right")

        bar = tk.Frame(self, bg=BG2)
        bar.pack(fill="x", padx=18, pady=(10, 8))
        self.dot = tk.Label(bar, text="●", bg=BG2, fg=DIM, font=("Microsoft YaHei UI", 13))
        self.dot.pack(side="left", padx=(12, 6), pady=9)
        self.status = tk.Label(bar, text="未启动", bg=BG2, fg=FG, font=FONT, anchor="w")
        self.status.pack(side="left")
        self.lnk = tk.Label(bar, text="", bg=BG2, fg=ACC, font=("Microsoft YaHei UI", 9),
                            cursor="hand2", anchor="w")
        self.lnk.pack(side="left", padx=(10, 0))
        self.lnk.bind("<Button-1>", lambda e: self.open_page())

        # 右边：端口可改，端口被占时也能在这儿换一个
        self.port_var = tk.StringVar(value=str(self._cfg_port()))
        tk.Button(bar, text="应用", command=self.apply_port, bg="#2b313b", fg="#c3c9d4",
                  relief="flat", font=("Microsoft YaHei UI", 9), padx=9, pady=3,
                  activebackground="#333a45", activeforeground=FG,
                  disabledforeground="#565d6b", cursor="hand2").pack(side="right", padx=(6, 10))
        self.port_entry = tk.Entry(bar, textvariable=self.port_var, width=6, bg="#0f1216", fg=FG,
                                   insertbackground=FG, relief="flat", justify="center",
                                   font=("Consolas", 10))
        self.port_entry.pack(side="right", ipady=2)
        self.port_entry.bind("<Return>", lambda e: self.apply_port())
        tk.Label(bar, text="端口", bg=BG2, fg=DIM,
                 font=("Microsoft YaHei UI", 9)).pack(side="right", padx=(0, 6))

        row1 = tk.Frame(self, bg=BG)
        row1.pack(fill="x", padx=18, pady=(2, 4))
        self.b_start = self._btn(row1, "启动服务", self.do_start, primary=True)
        self.b_open = self._btn(row1, "打开页面", self.open_page)
        self.b_stop = self._btn(row1, "停止服务", self.do_stop)
        for b in (self.b_start, self.b_open, self.b_stop):
            b.pack(side="left", padx=(0, 8))

        row2 = tk.Frame(self, bg=BG)
        row2.pack(fill="x", padx=18, pady=(0, 10))
        self.b_check = self._btn(row2, "检查更新", self.do_check)
        self.b_upd = self._btn(row2, "立即更新", self.do_update, accent=True)
        self.b_dir = self._btn(row2, "打开文件夹", self.open_dir)
        for b in (self.b_check, self.b_upd, self.b_dir):
            b.pack(side="left", padx=(0, 8))

        box = tk.Frame(self, bg=BG2)
        box.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        self.txt = tk.Text(box, bg=BG2, fg=FG, insertbackground=FG, font=FONT_M,
                           relief="flat", borderwidth=0, wrap="word", padx=10, pady=8,
                           state="disabled")
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("Dark.Vertical.TScrollbar", background="#333a45", troughcolor=BG2,
                     bordercolor=BG2, arrowcolor=DIM, relief="flat", gripcount=0)
        st.map("Dark.Vertical.TScrollbar", background=[("active", "#454d5a")])
        sb = ttk.Scrollbar(box, orient="vertical", command=self.txt.yview,
                           style="Dark.Vertical.TScrollbar")
        self.txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt.pack(side="left", fill="both", expand=True)

        self.txt.tag_configure("ok", foreground=OK)
        self.txt.tag_configure("warn", foreground=WARN)
        self.txt.tag_configure("bad", foreground=BAD)
        self.txt.tag_configure("dim", foreground=DIM)
        self._refresh_buttons()

    def _btn(self, parent, text, cmd, primary=False, accent=False):
        bg = ACC if accent else ("#2b313b" if primary else "#1b1f26")
        fg = "#0d1117" if accent else ("#e6e9ef" if primary else "#c3c9d4")
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, font=FONT,
                      relief="flat", borderwidth=0, padx=16, pady=7,
                      disabledforeground="#565d6b",
                      activebackground="#7ab3ff" if accent else "#333a45",
                      activeforeground=fg, cursor="hand2")
        return b

    def log(self, s, tag=None):
        def put():
            self.txt.configure(state="normal")
            self.txt.insert("end", s + "\n", tag or ())
            self.txt.see("end")
            self.txt.configure(state="disabled")
        if threading.current_thread() is threading.main_thread():
            put()
        else:
            self.after(0, put)

    def _refresh_buttons(self):
        up = self.httpd is not None
        self.b_start.configure(state="disabled" if up or self.busy else "normal")
        self.b_stop.configure(state="normal" if up else "disabled")
        self.b_open.configure(state="normal" if up else "disabled")
        st = "disabled" if self.busy else "normal"
        self.b_check.configure(state=st)
        self.b_upd.configure(state=st)

    def _refresh_ver(self):
        v = updater.read_version(APP) or "v?"
        c = updater.local_commit(APP) if updater.git_available(APP) else ""
        if not c and (APP / "version.json").exists():
            import json as _j
            try:
                c = _j.loads((APP / "version.json").read_text(encoding="utf-8")).get("commit", "")
            except Exception:
                c = ""
        self.ver.configure(text=f"{v}" + (f" · {c}" if c else ""))

    def _set_state(self, on, url=""):
        self.dot.configure(fg=OK if on else DIM)
        self.status.configure(text="运行中" if on else "未启动")
        self.lnk.configure(text=url or "")
        self._refresh_buttons()

    # ---------- 服务 ----------
    def _autostart(self):
        try:
            self.do_start(quiet=False)
        except Exception:
            self.log(traceback.format_exc(), "bad")

    def _load_server(self):
        p = APP / "server.py"
        if not p.exists():
            raise RuntimeError("找不到 server.py，启动器要和工作台放在同一目录")
        if str(APP) not in sys.path:
            sys.path.insert(0, str(APP))
        spec = importlib.util.spec_from_file_location("lulu_server", str(p))
        m = importlib.util.module_from_spec(spec)
        sys.modules["lulu_server"] = m
        spec.loader.exec_module(m)
        return m

    def do_start(self, quiet=False):
        if self.httpd is not None:
            return
        port = self._cfg_port()

        # 端口已经有本工具的服务在跑（上次没退干净，或命令行起的），直接认
        if self._probe(port):
            self.url = f"http://127.0.0.1:{port}/"
            self.log(f"端口 {port} 上已经有服务，直接连", "ok")
            self._set_state(True, self.url)
            if not quiet:
                self.open_page()
            return

        # 被别的程序占了就往后找一个空的，别让用户卡在报错上
        if not self._port_free(port):
            alt = self._next_free(port)
            self.log(f"端口 {port} 被别的程序占了，自动改用 {alt}", "warn")
            port = alt
            self._save_cfg_port(port)
            self.port_var.set(str(port))

        self.log("加载服务端…")
        self.mod = self._load_server()
        try:
            self.httpd = self.mod.ThreadingHTTPServer(("127.0.0.1", port), self.mod.Handler)
        except OSError:
            port = self._next_free(port)
            self.log(f"还是起不来，再换 {port}", "warn")
            self._save_cfg_port(port)
            self.port_var.set(str(port))
            self.httpd = self.mod.ThreadingHTTPServer(("127.0.0.1", port), self.mod.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{port}/"
        self.log(f"服务已启动：{self.url}", "ok")
        self._set_state(True, self.url)
        if not quiet:
            self.open_page()

    def do_stop(self):
        if self.httpd is None:
            return
        self.log("停止服务…")
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass
        self.httpd = None
        self.thread = None
        self._set_state(False)
        self.log("已停止", "dim")

    # ---------- 端口 ----------
    def _cfg_port(self) -> int:
        cfgp = APP / "config.json"
        if cfgp.exists():
            try:
                return int(json.loads(cfgp.read_text(encoding="utf-8")).get("port") or 8792)
            except Exception:
                pass
        return 8792

    def _save_cfg_port(self, port: int):
        cfgp = APP / "config.json"
        data = {}
        if cfgp.exists():
            try:
                data = json.loads(cfgp.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                data = {}
        data["port"] = int(port)
        cfgp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _port_free(port: int) -> bool:
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False
        finally:
            s.close()

    def _next_free(self, start: int) -> int:
        for p in range(start + 1, min(start + 80, 65535)):
            if self._port_free(p):
                return p
        return start

    def apply_port(self):
        txt = (self.port_var.get() or "").strip()
        if not txt.isdigit() or not (1 <= int(txt) <= 65535):
            messagebox.showwarning("端口不对", "端口要填 1-65535 之间的整数")
            self.port_var.set(str(self._cfg_port()))
            return
        port = int(txt)
        running = self.httpd is not None
        cur = self._cfg_port()
        if port == cur and running:
            self.log(f"已经在用 {port} 了", "dim")
            return
        if not self._port_free(port) and port != cur:
            alt = self._next_free(port)
            if not messagebox.askyesno(
                    "这个端口被占了",
                    f"{port} 已经被别的程序占用。\n换成空闲的 {alt} 吗？"):
                self.port_var.set(str(cur))
                return
            port = alt
            self.port_var.set(str(port))

        self._save_cfg_port(port)
        self.log(f"端口设为 {port}（已写进 config.json）", "ok")
        if running:
            self.log("按新端口重启服务…", "dim")
            self.do_stop()
            self.after(250, lambda: self._restart_quiet())
        else:
            self.log("下次启动就用这个端口", "dim")

    def _restart_quiet(self):
        try:
            self.do_start(quiet=False)
        except Exception:
            self.log(traceback.format_exc(), "bad")

    @staticmethod
    def _probe(port) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=2.5) as r:
                if r.status != 200:
                    return False
                # 端口上的 200 未必是本工作台，认一下 /api/state 的结构
                data = json.loads(r.read().decode("utf-8", "ignore") or "{}")
                return "targets" in data
        except Exception:
            return False

    def open_page(self):
        if not self.url:
            self.log("还没启动服务", "warn")
            return
        # Windows 上走 ShellExecute，不要经过 webbrowser 内部的 cmd /c start（会闪黑框）
        try:
            if os.name == "nt":
                os.startfile(self.url)
                return
        except Exception:
            pass
        webbrowser.open(self.url)

    def open_dir(self):
        try:
            subprocess.Popen(["explorer", str(APP)],
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            pass

    # ---------- 更新 ----------
    def do_check(self):
        if self.busy:
            return
        self.busy = True
        self._refresh_buttons()
        self.log("检查更新…")

        def job():
            try:
                info = updater.check(APP)
                self.last_check = info
                if info.get("error"):
                    self.log("检查失败：" + info["error"], "bad")
                elif info.get("behind"):
                    self.log(f"有新版本（本地 {info.get('local') or '?'} → 远端 {info.get('remote')}）", "warn")
                    for ln in info.get("log") or []:
                        self.log("  " + ln, "dim")
                    self.log("点「立即更新」拉下来", "warn")
                else:
                    self.log(f"已是最新（{info.get('remote') or '?'}）", "ok")
            except Exception:
                self.log(traceback.format_exc(), "bad")
            finally:
                self.busy = False
                self.after(0, self._refresh_buttons)

        threading.Thread(target=job, daemon=True).start()

    def do_update(self, force=False):
        if self.busy:
            return
        info = self.last_check
        if not info or info.get("error"):
            self.log("先点一下「检查更新」", "warn")
            return
        if info.get("mode") == "git" and info.get("dirty") and not force:
            n = len(info["dirty"])
            if not messagebox.askyesno(
                    "本地有未提交的改动",
                    f"检测到 {n} 个文件改过没提交：\n\n" + "\n".join(info["dirty"][:8]) +
                    ("\n…" if n > 8 else "") +
                    "\n\n继续会把它们备份到 backup\\ 然后强制对齐远端。要这样做吗？"):
                self.log("已取消更新", "dim")
                return
            force = True

        self.busy = True
        self._refresh_buttons()
        was_up = self.httpd is not None
        if was_up:
            self.log("更新前先停服务…", "dim")
            self.after(0, self.do_stop)

        def job():
            ok = False
            try:
                r = updater.do_update(APP, force=force, log=lambda s: self.log(s, "dim"))
                if r.get("ok"):
                    ok = True
                    self.log("更新完成：" + (r.get("msg") or ""), "ok")
                    if r.get("backup"):
                        self.log("改动已备份：" + r["backup"], "dim")
                    self.after(0, self._refresh_ver)
                else:
                    self.log("更新没成：" + (r.get("msg") or ""), "bad")
            except Exception:
                self.log(traceback.format_exc(), "bad")
            finally:
                self.busy = False
                self.after(0, self._refresh_buttons)
                if ok:
                    self.after(300, lambda: self._restart(was_up))

        threading.Thread(target=job, daemon=True).start()

    def _restart(self, was_up):
        if not was_up:
            self.log("点「启动服务」就能用新版", "ok")
            return
        try:
            self.do_start(quiet=True)
        except Exception:
            self.log("重启失败，关掉启动器重开一次", "bad")


def main():
    app = Launcher()
    app.mainloop()


if __name__ == "__main__":
    main()