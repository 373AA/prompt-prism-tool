# -*- coding: utf-8 -*-
"""脱离 ComfyUI，直接调 WD14 / Booru-Tagger 的 onnx 反推模型。

预处理按各插件源码复刻：
  wd    : NHWC、RGB→BGR、白底、不归一化
  pixai : NCHW、RGB、灰底(128)、/255 + (x-0.5)/0.5、取第 3 个输出
          v1.0 改黑底(0) + BILINEAR，只有一个输出且是 logits（要 sigmoid）
  camie : NCHW、RGB、米色底、ImageNet 归一化、取第 2 个输出再 sigmoid
"""
from __future__ import annotations

import csv
import io
import json
import os
import time
from pathlib import Path

import numpy as np

try:
    import onnxruntime as ort
except ImportError:  # pragma: no cover
    ort = None

from PIL import Image

_ROOT = Path(__file__).resolve().parent.parent

# 包内 taggers\ 始终扫描；额外的模型目录写在仓库外的 taggers.extra.txt（每行一个，
# # 开头是注释），或设环境变量 LULU_TAGGER_DIRS（分号分隔）。都不配就只扫包内。
def _extra_dirs() -> list[str]:
    out: list[str] = []
    f = _ROOT / "taggers.extra.txt"
    if f.is_file():
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s and not s.startswith("#"):
                    out.append(s)
        except OSError:
            pass
    out += [s.strip() for s in os.environ.get("LULU_TAGGER_DIRS", "").split(";") if s.strip()]
    return list(dict.fromkeys(out))


def _sid_for(path: str) -> str:
    """按目录名还原 id 前缀，让已有配置里的 wd14:: / booru:: 能对上。"""
    low = str(path).lower()
    if "wd14" in low or "eva02" in low:
        return "wd14"
    if "booru" in low or "pixai" in low:
        return "booru"
    return "extra"


DEFAULT_SOURCES = [
    {"id": "wd14", "name": "内置权重", "dir": str(_ROOT / "taggers"), "by_kind": True},
    *[
        {"id": _sid_for(d), "name": Path(d).parent.name or "自定义目录", "dir": d}
        for d in _extra_dirs()
    ],
]

# 包内目录是混装的，按模型类型还原 id 前缀，好跟已有配置对上
KIND_PREFIX = {"pixai": "booru", "camie": "booru", "cl1": "booru", "cl2": "booru"}

# 各模型的推荐阈值（取自两个插件的 models.json / 默认值）
PRESET = {
    "pixai-tagger-v0.9": (0.30, 0.85),
    "pixai-tagger-v1.0": (0.35, 0.27),
    "camie-tagger-v2": (0.492, 0.492),
    "cl-tagger-v1": (0.55, 0.60),
    "cl-tagger-v2": (0.55, 0.55),
}
DEFAULT_TH = (0.35, 0.85)

_SESSIONS: dict[str, object] = {}
_TAGS: dict[str, list[dict]] = {}


def kind_of(name: str) -> str:
    n = name.lower()
    if n.startswith("pixai"):
        return "pixai"
    if n.startswith("camie"):
        return "camie"
    if n.startswith("cl-tagger-v2"):
        return "cl2"
    if n.startswith("cl-tagger-v1"):
        return "cl1"
    return "wd"


def preset_of(name: str) -> tuple[float, float]:
    for k, v in PRESET.items():
        if name.lower().startswith(k):
            return v
    return DEFAULT_TH


_CAT_FROM_SPLIT = {"general": 0, "copyright": 0, "character": 4,
                   "style": 3, "meta": 3, "rating": 3}


def _csv_from_config(cfg_path: Path, out_path: Path) -> Path | None:
    """pixai v1.0 这类包只带 config.json（tags + tags_split），没现成 csv，
    就在旁边生成一份同格式的；顺序必须与 tags 一致，probs 是按这个顺序排的。"""
    if not cfg_path.is_file():
        return None
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        tags, split = cfg["tags"], cfg["tags_split"]
    except Exception:
        return None
    cats: list[int] = []
    for n, c in split:
        cats.extend([_CAT_FROM_SPLIT.get(n, 3)] * int(c))
    if len(cats) != len(tags):
        return None
    try:
        with open(out_path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "tag_id", "name", "category", "count", "ips"])
            for i, (t, c) in enumerate(zip(tags, cats)):
                w.writerow([i, "", t, c, "", "[]"])
    except OSError:
        return None
    return out_path


def _size_mb(onnx: Path) -> int:
    """外置权重的图（fp32.onnx + fp32.onnx.data）主文件只有几百 KB，把数据文件算进去。"""
    sz = onnx.stat().st_size
    if sz < 10 * 2 ** 20:
        datas = list(onnx.parent.glob("*.onnx.data"))
        if len(datas) == 1:
            sz += datas[0].stat().st_size
    return round(sz / 2 ** 20)


def scan(sources: list[dict] | None = None) -> list[dict]:
    """每个源只扫一层，避免子目录里的同一份模型被列两遍。"""
    out: list[dict] = []
    seen: set[str] = set()
    for src in (sources or DEFAULT_SOURCES):
        d = Path(src.get("dir", ""))
        if not d.is_dir():
            continue
        for onnx in sorted(d.glob("*.onnx")):
            name = onnx.stem
            csv_path = d / f"{name}.csv"
            if not csv_path.exists():
                csv_path = _csv_from_config(d / "config.json", csv_path)
            if not csv_path or not csv_path.exists():
                continue
            key = f"{name}|{onnx.stat().st_size}"
            if key in seen:
                continue
            seen.add(key)
            th, cth = preset_of(name)
            kind = kind_of(name)
            prefix = KIND_PREFIX.get(kind, src["id"]) if src.get("by_kind") else src["id"]
            out.append({
                "id": f"{prefix}::{name}",
                "name": name,
                "source": src["name"],
                "source_id": prefix,
                "onnx": str(onnx),
                "csv": str(csv_path),
                "kind": kind,
                "size_mb": _size_mb(onnx),
                "threshold": th,
                "char_threshold": cth,
            })
    out.sort(key=lambda x: (x["kind"] != "wd", -x["size_mb"]))
    return out


def _load_tags(csv_path: str) -> list[dict]:
    if csv_path in _TAGS:
        return _TAGS[csv_path]
    rows: list[dict] = []
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = [x.strip() for x in (reader.fieldnames or [])]
        if "name" not in fields:
            reader = csv.reader(open(csv_path, "r", encoding="utf-8", newline=""))
            next(reader, None)
            for r in reader:
                if len(r) >= 3:
                    rows.append({"name": r[1], "category": int(float(r[2] or 0))})
        else:
            for r in reader:
                try:
                    cat = int(float(r.get("category") or 0))
                except ValueError:
                    cat = 0
                rows.append({"name": (r.get("name") or "").strip(), "category": cat})
    _TAGS[csv_path] = rows
    return rows


def _session(path: str):
    """一个模型只缓存一份，串联/并发/单跑都复用，切换模式不用重载。"""
    if path in _SESSIONS:
        return _SESSIONS[path]
    if ort is None:
        raise RuntimeError("没装 onnxruntime，跑不了反推模型")
    so = ort.SessionOptions()
    so.log_severity_level = 3
    sess = ort.InferenceSession(path, sess_options=so,
                                providers=["CPUExecutionProvider"])
    _SESSIONS[path] = sess
    return sess


def _to_image(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


def _prep_wd(img: Image.Image, h: int):
    ratio = h / max(img.size)
    nw = max(1, int(img.size[0] * ratio))
    nh = max(1, int(img.size[1] * ratio))
    img = img.resize((nw, nh), Image.LANCZOS)
    sq = Image.new("RGB", (h, h), (255, 255, 255))
    sq.paste(img, ((h - nw) // 2, (h - nh) // 2))
    a = np.array(sq, dtype=np.float32)[:, :, ::-1]
    return np.expand_dims(a, 0)


def _prep_pad_norm(img: Image.Image, height: int, width: int,
                   pad=(128, 128, 128), mean=(0.5, 0.5, 0.5), std=(0.5, 0.5, 0.5),
                   resample=Image.LANCZOS):
    ratio = height / max(img.size)
    nw = max(1, int(img.size[0] * ratio))
    nh = max(1, int(img.size[1] * ratio))
    img = img.resize((nw, nh), resample)
    sq = Image.new("RGB", (height, height), pad)
    sq.paste(img, ((height - nw) // 2, (height - nh) // 2))
    a = np.asarray(sq, dtype=np.float32) / 255.0
    a = (a - np.array(mean, dtype=np.float32)) / np.array(std, dtype=np.float32)
    return a.transpose(2, 0, 1)[None]


def infer(model: dict, image_bytes: bytes, threshold: float | None = None,
          char_threshold: float | None = None, limit: int = 80) -> dict:
    t0 = time.time()
    sess = _session(model["onnx"])
    img = _to_image(image_bytes)
    kind = model["kind"]
    inp = sess.get_inputs()[0]
    shape = inp.shape

    if kind == "wd":
        h = int(shape[1]) if isinstance(shape[1], int) else 448
        feed = {inp.name: _prep_wd(img, h)}
        outs = [sess.get_outputs()[0].name]
    elif kind == "pixai":
        _, c, hh, ww = shape
        h = int(hh) if isinstance(hh, int) else 448
        # v0.9 是三个输出、取第 3 个、输出已是概率；v1.0 只有一个输出且是 logits，
        # 预处理也从灰底 128 换成黑底 0 + BILINEAR（跟着上游 tagger_ort.py）
        v1 = len(sess.get_outputs()) == 1
        if v1:
            feed = {inp.name: _prep_pad_norm(img, h, h, pad=(0, 0, 0),
                                             resample=Image.BILINEAR)}
            outs = [sess.get_outputs()[0].name]
        else:
            feed = {inp.name: _prep_pad_norm(img, h, h)}
            outs = [sess.get_outputs()[2].name]
    elif kind == "camie":
        _, c, hh, ww = shape
        h = int(hh) if isinstance(hh, int) else 512
        feed = {inp.name: _prep_pad_norm(img, h, h, pad=(124, 116, 104),
                                         mean=(0.485, 0.456, 0.406),
                                         std=(0.229, 0.224, 0.225))}
        outs = [o.name for o in sess.get_outputs()[:2]]
    else:  # cl-tagger 系：直接 resize 到方形做归一化
        _, c, hh, ww = shape
        h = int(hh) if isinstance(hh, int) else 384
        a = np.asarray(img.resize((h, h), Image.BICUBIC), dtype=np.float32) / 255.0
        feed = {inp.name: ((a - 0.5) / 0.5).transpose(2, 0, 1)[None]}
        outs = [sess.get_outputs()[0].name]

    res = sess.run(outs, feed)
    if kind == "camie":
        logits = res[1]
        probs = 1.0 / (1.0 + np.exp(-logits))
    elif kind in ("cl1", "cl2"):
        probs = 1.0 / (1.0 + np.exp(-res[0]))
    elif kind == "pixai" and len(sess.get_outputs()) == 1:
        probs = 1.0 / (1.0 + np.exp(-res[0].astype(np.float32)))
    else:
        probs = res[0]
    probs = np.asarray(probs).reshape(-1)

    tags = _load_tags(model["csv"])
    n = min(len(tags), probs.shape[0])
    th = float(threshold if threshold is not None else model["threshold"])
    cth = float(char_threshold if char_threshold is not None else model["char_threshold"])

    hits: list[dict] = []
    for i in range(n):
        p = float(probs[i])
        cat = tags[i]["category"]
        if cat == 0 and p > th:
            hits.append({"tag": tags[i]["name"], "score": round(p, 3), "category": 0})
        elif cat == 4 and p > cth:
            hits.append({"tag": tags[i]["name"], "score": round(p, 3), "category": 4})

    chars = [h for h in hits if h["category"] == 4]
    gens = [h for h in hits if h["category"] == 0]
    gens.sort(key=lambda x: -x["score"])
    out_tags = (chars + gens)[:limit]

    return {
        "ok": True,
        "text": ", ".join(t["tag"] for t in out_tags),
        "tags": out_tags,
        "count": len(out_tags),
        "model": model["name"],
        "kind": kind,
        "threshold": th,
        "ms": int((time.time() - t0) * 1000),
    }


def _norm(tag: str) -> str:
    return tag.replace(" ", "_").strip().lower()


def _short(name: str) -> str:
    """wd-eva02-large-tagger-v3 -> WD14；pixai-tagger-v0.9 -> PixAI"""
    n = name.lower()
    if n.startswith("pixai"):
        return "PixAI"
    if n.startswith("camie"):
        return "Camie"
    if n.startswith("cl-tagger-v2"):
        return "CLv2"
    if n.startswith("cl-tagger-v1"):
        return "CLv1"
    return "WD14"


def _th_of(m: dict, key: str, glob: float | None):
    """每个模型可以带自己的阈值（双模型时两者分开调）；没带才退回全局值。"""
    v = m.get(key)
    if v not in (None, ""):
        return float(v)
    return glob


def infer_multi(models: list[dict], image_bytes: bytes,
                threshold: float | None = None, char_threshold: float | None = None,
                limit: int = 90, serial: bool = False,
                consensus_only: bool = False) -> dict:
    """跑多个反推模型，按并集合并并标记来源。

    serial   : True 一个跑完再跑下一个（session 常驻内存，第二次起只花推理时间）
               False 线程池并发
    consensus_only : 只把「多模型都认」的喂进链路，单模型标签记为 dropped 返回，
                     不参与提示词，但在 UI 上照样能看到被丢了哪些。

    同一个标签（下划线/空格归一后同名）被几个模型命中，就记几个来源：
      both / WD14 / PixAI …
    分数取各模型最大值；类别 character(4) 优先于 general(0)。
    """
    from concurrent.futures import ThreadPoolExecutor

    t0 = time.time()
    models = [m for m in models if m]
    if not models:
        raise RuntimeError("没有可用的反推模型")
    if len(models) == 1:
        r = infer(models[0], image_bytes,
                  _th_of(models[0], "threshold", threshold),
                  _th_of(models[0], "char_threshold", char_threshold), limit)
        r["run_mode"] = "single"
        r["dropped"] = []
        r["kept"] = r["count"]
        r["consensus"] = None
        r["consensus_only"] = False
        return r

    parts: dict[str, dict] = {}
    if serial:
        for m in models:
            parts[m["id"]] = infer(m, image_bytes,
                                   _th_of(m, "threshold", threshold),
                                   _th_of(m, "char_threshold", char_threshold), 300)
    else:
        with ThreadPoolExecutor(max_workers=len(models)) as ex:
            futs = {m["id"]: ex.submit(infer, m, image_bytes,
                                       _th_of(m, "threshold", threshold),
                                       _th_of(m, "char_threshold", char_threshold), 300)
                    for m in models}
            parts = {mid: f.result() for mid, f in futs.items()}

    merged: dict[str, dict] = {}
    per_model: list[dict] = []
    for m in models:
        r = parts[m["id"]]
        short = _short(m["name"])
        per_model.append({"model": m["name"], "short": short,
                          "count": r["count"], "ms": r["ms"]})
        for t in r["tags"]:
            k = _norm(t["tag"])
            e = merged.get(k)
            if e is None:
                merged[k] = {"tag": t["tag"], "score": t["score"],
                             "category": t["category"], "src": [short]}
            else:
                if short not in e["src"]:
                    e["src"].append(short)
                e["score"] = max(e["score"], t["score"])
                if t["category"] == 4:
                    e["category"] = 4

    all_tags = list(merged.values())
    for t in all_tags:
        t["hits"] = len(t["src"])
        t["status"] = "both" if t["hits"] > 1 else t["src"][0]
        t["dropped"] = bool(consensus_only and t["hits"] == 1)

    def rank(t: dict):
        return (0 if t["category"] == 4 else 1, -t["hits"], -t["score"])

    all_tags.sort(key=rank)
    all_tags = all_tags[:limit]

    both = [t for t in all_tags if t["hits"] > 1]
    singles: dict[str, list[dict]] = {}
    for t in all_tags:
        if t["hits"] == 1:
            singles.setdefault(t["src"][0], []).append(t)

    kept = both if consensus_only else all_tags
    dropped = [t for t in all_tags if t["hits"] == 1] if consensus_only else []

    blocks = []
    if both:
        blocks.append(f"【{len(models)} 个模型都认（高置信）】"
                      + ", ".join(t["tag"] for t in both))
    if not consensus_only:
        for short, lst in singles.items():
            blocks.append(f"【只有 {short} 认（需重点复核）】"
                          + ", ".join(t["tag"] for t in lst))

    return {
        "ok": True,
        "text": "\n".join(blocks),
        "flat": ", ".join(t["tag"] for t in kept),
        "tags": all_tags,
        "count": len(all_tags),
        "kept": len(kept),
        "dropped": dropped,
        "consensus": len(both),
        "consensus_only": consensus_only,
        "run_mode": "serial" if serial else "parallel",
        "model": " + ".join(m["name"] for m in models),
        "models": per_model,
        "kind": "multi",
        "threshold": float(models[0].get("threshold") or 0.35),
        "threshold2": (float(models[1].get("threshold") or 0.3)
                       if len(models) > 1 else None),
        "ms": int((time.time() - t0) * 1000),
    }