# -*- coding: utf-8 -*-
"""扫描本地 gguf 模型，并自动配对视觉投影文件（mmproj）。"""
from __future__ import annotations

import re
from pathlib import Path

# 量化后缀，用来从文件名里剥出"模型基名"
_QUANT = re.compile(
    r"[-_.](?:I?Q\d(?:_[A-Z0-9]+)*|BF16|F16|F32|FP16|FP32|MTP)$", re.IGNORECASE)


def _base(name: str) -> str:
    """去掉量化与 mmproj 标记，留模型基名，用于模糊配对。"""
    s = name.lower()
    if s.startswith("mmproj-"):
        s = s[7:]
    elif s.startswith("mmproj_"):
        s = s[7:]
    s = s.replace("-mmproj", "")
    prev = None
    while prev != s:
        prev = s
        s = _QUANT.sub("", s)
    return s.strip("-_.")


def _all_gguf(roots: list[str]) -> list[Path]:
    out: list[Path] = []
    for root in roots:
        p = Path(root)
        if not p.is_dir():
            continue
        for f in p.rglob("*.gguf"):
            try:
                if f.is_file():
                    out.append(f)
            except OSError:
                continue
    return out


def scan(roots: list[str]) -> list[dict]:
    """返回可用的主模型列表，每个都带配对到的 mmproj（没有则为空）。"""
    files = _all_gguf(roots)
    mmprojs = [f for f in files if "mmproj" in f.name.lower()]
    mains = [f for f in files if "mmproj" not in f.name.lower()]

    items: list[dict] = []
    for m in mains:
        mb = _base(m.stem)
        best: Path | None = None
        best_score = 0
        for mm in mmprojs:
            pb = _base(mm.stem)
            if not pb or not mb:
                continue
            # 基名互相包含就算配对，长度差越小越可信
            if pb in mb or mb in pb:
                score = 100 - abs(len(pb) - len(mb))
                if score > best_score:
                    best, best_score = mm, score
        if best:
            pass
        try:
            size = m.stat().st_size / 2**30
        except OSError:
            size = 0
        items.append({
            "id": str(m),
            "name": m.stem,
            "dir": m.parent.name,
            "file": str(m),
            "mmproj": str(best) if best else "",
            "size_gb": round(size, 2),
            "vision": bool(best),
        })

    items.sort(key=lambda x: (not x["vision"], -x["size_gb"]))
    return items