# -*- coding: utf-8 -*-
"""两条通道：本地 llama-server（自动起停）与任意 OpenAI 兼容 API。"""
from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import requests

# 打包成 windowed exe 后没有控制台，外部命令一不小心就弹黑框
_NO_WIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# 智谱免费视觉模型的输出上限（超了返回 400 code 1210）
MODEL_MAX_TOKENS = {
    "glm-4.6v-flash": 1024,
    "glm-4v-flash": 1024,
}


def _pids_via_iphlpapi(port: int) -> list[int]:
    """直接问系统要端口归属，不起 netstat 进程，也就不会闪黑框。"""
    import ctypes
    from ctypes import wintypes

    AF_INET = 2
    TCP_TABLE_OWNER_PID_LISTENER = 3
    MIB_TCP_STATE_LISTEN = 2

    class MIB_TCPROW_OWNER_PID(ctypes.Structure):
        _fields_ = [("dwState", wintypes.DWORD), ("dwLocalAddr", wintypes.DWORD),
                    ("dwLocalPort", wintypes.DWORD), ("dwRemoteAddr", wintypes.DWORD),
                    ("dwRemotePort", wintypes.DWORD), ("dwOwningPid", wintypes.DWORD)]

    iphlpapi = ctypes.windll.iphlpapi
    size = wintypes.DWORD(0)
    iphlpapi.GetExtendedTcpTable(None, ctypes.byref(size), False, AF_INET,
                                 TCP_TABLE_OWNER_PID_LISTENER, 0)
    if size.value <= 0:
        return []
    buf = ctypes.create_string_buffer(size.value)
    rc = iphlpapi.GetExtendedTcpTable(buf, ctypes.byref(size), False, AF_INET,
                                      TCP_TABLE_OWNER_PID_LISTENER, 0)
    if rc != 0:
        raise OSError(rc)

    count = ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD)).contents.value
    rows = ctypes.cast(ctypes.byref(buf, ctypes.sizeof(wintypes.DWORD)),
                       ctypes.POINTER(MIB_TCPROW_OWNER_PID))
    pids = set()
    for i in range(count):
        row = rows[i]
        if row.dwState != MIB_TCP_STATE_LISTEN:
            continue
        local_port = socket.ntohs(row.dwLocalPort & 0xFFFF)
        if local_port == port:
            pids.add(int(row.dwOwningPid))
    return sorted(pids)


# ---------------------------------------------------------------- 进程工具
def _pids_on_port(port: int) -> list[int]:
    if sys.platform != "win32":
        return []
    try:
        return _pids_via_iphlpapi(port)
    except Exception:  # noqa: BLE001
        pass
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, timeout=8, creationflags=_NO_WIN,
        ).stdout.decode("gbk", "ignore")
    except Exception:  # noqa: BLE001
        return []
    pids = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
            try:
                pids.add(int(parts[4]))
            except ValueError:
                pass
    return sorted(pids)


def _kill(pid: int) -> None:
    try:
        subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                       capture_output=True, timeout=8, creationflags=_NO_WIN)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- 本地服务
class LocalServer:
    def __init__(self, conf: dict):
        c = conf.get("local") or {}
        self.port = int(c.get("port", 8091))
        self.ctx = int(c.get("ctx", 32768))
        self.ngl = int(c.get("ngl", 99))
        self.fa = str(c.get("flash_attn", "on"))
        self.wait = int(c.get("wait_sec", 180))
        self.extra = list(c.get("extra_args") or ["--jinja"])
        self.exe = str(conf.get("llama_exe") or "")
        self.model = str(conf.get("local_model") or "")
        self.mmproj = str(conf.get("local_mmproj") or "")
        self.ctx_cap = int(c.get("ctx_max", 32768))
        self.proc: subprocess.Popen | None = None

    # -- 状态
    def ready(self) -> bool:
        try:
            r = requests.get(f"http://127.0.0.1:{self.port}/health", timeout=3)
            return r.status_code == 200
        except Exception:  # noqa: BLE001
            return False

    def running(self) -> bool:
        return bool(_pids_on_port(self.port))

    # -- 起停
    def start(self) -> tuple[bool, str]:
        if not self.exe or not Path(self.exe).exists():
            return False, f"llama-server 不存在：{self.exe or '(未配置)'}"
        if not self.model or not Path(self.model).exists():
            return False, f"模型不存在：{self.model or '(未配置)'}"
        if self.ready():
            return True, "已经在跑"
        if self.running():                      # 端口被残留进程占着，先清掉
            for pid in _pids_on_port(self.port):
                _kill(pid)
            time.sleep(1.5)

        args = [
            self.exe, "-m", self.model,
            "--port", str(self.port), "-c", str(self.ctx),
            "-ngl", str(self.ngl), "-fa", self.fa,
            "--host", "127.0.0.1",
        ]
        if self.mmproj and Path(self.mmproj).exists():
            args += ["--mmproj", self.mmproj]
        args += self.extra

        logdir = Path(self.exe).parent / "logs"
        logdir.mkdir(exist_ok=True)
        log = open(logdir / "prism-server.log", "ab", buffering=0)
        self.proc = subprocess.Popen(
            args, cwd=str(Path(self.exe).parent),
            stdout=log, stderr=log, stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

        t0 = time.time()
        while time.time() - t0 < self.wait:
            if self.ready():
                return True, f"已启动（{time.time()-t0:.0f}s）"
            if self.proc.poll() is not None:
                tail = ""
                try:
                    tail = (logdir / "prism-server.log").read_text(
                        "utf-8", "ignore")[-600:]
                except OSError:
                    pass
                return False, "进程退出了，看 logs\\prism-server.log\n" + tail
            time.sleep(1.5)
        return False, f"等了 {self.wait}s 还没起来，可能显存不够，看 logs\\prism-server.log"

    def stop(self) -> str:
        pids = _pids_on_port(self.port)
        for pid in pids:
            _kill(pid)
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except Exception:  # noqa: BLE001
                pass
        self.proc = None
        time.sleep(0.5)
        return f"已停 {len(pids)} 个进程" if pids else "本来就没在跑"

    # -- 地址
    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"


# ---------------------------------------------------------------- 请求
def _endpoint(base_url: str) -> str:
    u = (base_url or "").strip().rstrip("/")
    if not u:
        return ""
    if u.endswith("/chat/completions"):
        return u
    if u.endswith("/v1") or re.search(r"/v\d+[a-z0-9]*$", u):
        # 方舟这类地址本身就是 .../api/v3，再接 /v1 会 404
        return u + "/chat/completions"
    return u + "/v1/chat/completions"


def _strip_think(t: str) -> str:
    """砍掉思考型模型的 think 块，只留正文。"""
    cut = -1
    for m in ("end_of_thought>", "</" "think>"):
        i = t.find(m)
        if i != -1 and (cut == -1 or i < cut):
            cut = i + len(m)
    return t[cut:] if cut != -1 else t


def chat_stream(base_url: str, key: str, model: str, messages: list,
                cfg: dict, on_delta=None) -> dict:
    """流式调用 OpenAI 兼容接口，边收边回调。返回 {text, tokens, finish}。"""
    url = _endpoint(base_url)
    if not url:
        raise RuntimeError("没有可用的接口地址")

    # 模型排队/过载（429、503）时按 api.fallback_models 依次降级，
    # 这样 glm-4.6v-flash 高峰期卡住，整次反推也不会直接失败。
    models: list[str] = [model or "local"]
    for m in ((cfg.get("api") or {}).get("fallback_models") or []):
        m = (m or "").strip()
        if m and m not in models:
            models.append(m)

    body = {
        "model": models[0],
        "messages": messages,
        "temperature": float(cfg.get("temperature", 0.3)),
        "max_tokens": int(cfg.get("max_tokens", 3000)),
        "stream": True,
    }
    ctk = cfg.get("chat_template_kwargs")
    if ctk:
        body["chat_template_kwargs"] = ctk

    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    timeout = int(cfg.get("timeout_sec", 900))
    last_err = ""

    for i, mdl in enumerate(models):
        body["model"] = mdl
        # 部分 GLM 视觉模型的 max_tokens 上限只有 1024，超了直接 400
        mt = int(cfg.get("max_tokens", 3000))
        cap = MODEL_MAX_TOKENS.get(mdl)
        if cap:
            mt = min(mt, cap)
        body["max_tokens"] = mt
        if "thinking" in mdl:
            # 思考型模型默认关掉思考，免得  thinking 块污染分段解析
            body["thinking"] = {"type": "disabled"}
        else:
            body.pop("thinking", None)

        parts: list[str] = []
        finish = ""
        usage: dict = {}
        busy = False

        # 思考型模型会先吐  thinking... ，这段不往界面抛
        gate = {"buf": "", "open": False}

        def _emit(piece: str) -> None:
            if gate["open"]:
                if on_delta:
                    on_delta(piece)
                return
            gate["buf"] += piece
            b = gate["buf"]
            if "end_of_thought>" in b:
                gate["open"] = True
                tail = b.split("end_of_thought>", 1)[1]
                gate["buf"] = ""
                if tail and on_delta:
                    on_delta(tail)
            elif not b.lstrip().startswith("<") or (
                ">" in b[:24] and "think" not in b[:24].lower()
            ):
                gate["open"] = True
                gate["buf"] = ""
                if on_delta:
                    on_delta(b)

        with requests.post(url, headers=headers, json=body,
                           stream=True, timeout=(30, timeout)) as r:
            if r.status_code in (429, 503) and i + 1 < len(models):
                # 模型排队/过载：换下一个模型再试
                last_err = f"{mdl} HTTP {r.status_code}: {r.text[:200]}"
                busy = True
            elif r.status_code >= 400:
                detail = r.text[:800]
                raise RuntimeError(f"HTTP {r.status_code}: {detail}")
            else:
                for raw in r.iter_lines(decode_unicode=False):
                    if not raw:
                        continue
                    line = raw.decode("utf-8", "ignore").strip()
                    if line.startswith("data:"):
                        line = line[5:].strip()
                    if not line or line == "[DONE]":
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if obj.get("usage"):
                        usage = obj["usage"]
                    ch = (obj.get("choices") or [{}])[0]
                    delta = ch.get("delta") or {}
                    piece = delta.get("content") or ""
                    if piece:
                        parts.append(piece)
                        _emit(piece)
                    if ch.get("finish_reason"):
                        finish = ch["finish_reason"]

        if busy:
            continue

        text = _strip_think("".join(parts))

        return {
            "text": text,
            "tokens": usage.get("completion_tokens") or 0,
            "prompt_tokens": usage.get("prompt_tokens") or 0,
            "finish": finish,
            "model": mdl,
        }

    raise RuntimeError("模型都不可用：" + (last_err or "未知原因"))