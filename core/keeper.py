# -*- coding: utf-8 -*-
"""把每次反推用到的原图留一份到 output/日期/ 下。

只存图，不存结果。同一张图在一个进程里只落一次盘（按内容 hash 去重），
避免「面板反推一次 + 开始反推再跑一次」留两份一样的。
出错一律吞掉——留档是顺手的事，不能因为它打断反推。
"""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"

_seen: dict[str, str] = {}


def _ext(raw: bytes) -> str:
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if raw[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if raw[:2] == b"BM":
        return ".bmp"
    return ".png"


def save(raw: bytes, prefix: str = "") -> str:
    """落盘并返回相对项目根的路径（如 output/2026-12-09/143022_pure.png）。失败返回空串。"""
    if not raw:
        return ""
    try:
        h = hashlib.sha1(raw).hexdigest()
        if h in _seen and (ROOT / _seen[h]).is_file():
            return _seen[h]
        now = time.localtime()
        d = OUT / time.strftime("%Y-%m-%d", now)
        d.mkdir(parents=True, exist_ok=True)
        stem = time.strftime("%H%M%S", now) + (f"_{prefix}" if prefix else "")
        ext = _ext(raw)
        p, n = d / (stem + ext), 1
        while p.exists():
            p = d / f"{stem}_{n}{ext}"
            n += 1
        p.write_bytes(raw)
        rel = p.relative_to(ROOT).as_posix()
        _seen[h] = rel
        return rel
    except Exception:  # noqa: BLE001
        return ""


def where() -> str:
    """给界面显示用：今天的目录。"""
    return str(OUT / time.strftime("%Y-%m-%d", time.localtime()))


def reveal() -> dict:
    """在资源管理器里打开 output 目录（只认这个固定路径，不接受外部传参）。"""
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        os.startfile(str(OUT))  # noqa: S606  Windows 专用
        return {"ok": True, "path": str(OUT)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "path": str(OUT), "msg": f"{type(e).__name__}: {e}"}