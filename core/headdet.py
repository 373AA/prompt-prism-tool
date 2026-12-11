# -*- coding: utf-8 -*-
"""人头裁切：先用 ADetailer 的 face_yolov8n（已转 ONNX）框出人脸，再向上外扩成头部，
裁一小块喂给视觉模型认角色。

为什么裁：全身图里脸只占几十像素，大模型看图认角色经常糊；把头部裁出来放大，
同一个模型认角色明显更准，token 也更省。

只依赖 onnxruntime + numpy + Pillow，跟 tagger 共用同一套运行时，不带 torch。
权重放在 models/detect/face_yolov8n.onnx，找不到就跳过裁切、按原图发。
"""
from __future__ import annotations

import ast
import hashlib
import io
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DET_DIR = ROOT / "models" / "detect"
# 首选「头+发」分割模型（框出来就是整个人头，动漫图最准）；
# 找不到再退回人脸模型，把脸框往上外扩成头部。
DEFAULT_HEAD = DET_DIR / "headhair_y8m.onnx"
DEFAULT_FACE = DET_DIR / "face_yolov8n.onnx"

IMGSZ = 640
_SESSIONS: dict = {}
_CACHE: dict = {}          # 图片哈希 -> 头部框，同一张图只检测一次


def _session(path: Path):
    key = str(path)
    if key in _SESSIONS:
        return _SESSIONS[key]
    try:
        import onnxruntime as ort
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"没装 onnxruntime：{e}") from e
    so = ort.SessionOptions()
    so.log_severity_level = 3
    sess = ort.InferenceSession(str(path), sess_options=so,
                                providers=["CPUExecutionProvider"])
    _SESSIONS[key] = sess
    return sess


def _n_classes(sess, cols: int) -> int:
    """类别数：优先读 ONNX 里 ultralytics 存的 names，读不到再按通道数猜。"""
    try:
        raw = sess.get_modelmeta().custom_metadata_map.get("names") or ""
        d = ast.literal_eval(raw)
        if isinstance(d, dict) and d:
            return len(d)
    except Exception:  # noqa: BLE001
        pass
    return max(1, cols - 4) if cols <= 8 else 1


def _letterbox(img: Image.Image, size: int = IMGSZ):
    """等比缩放到 size 内，右下补灰，返回 (数组, 比例, 左填充, 上填充)。"""
    w, h = img.size
    r = min(size / w, size / h)
    nw, nh = max(1, int(round(w * r))), max(1, int(round(h * r)))
    canvas = Image.new("RGB", (size, size), (114, 114, 114))
    canvas.paste(img.resize((nw, nh), Image.LANCZOS), ((size - nw) // 2, (size - nh) // 2))
    arr = np.asarray(canvas, dtype=np.float32)[:, :, ::-1] / 255.0   # BGR
    return np.ascontiguousarray(arr.transpose(2, 0, 1)[None]), r, (size - nw) // 2, (size - nh) // 2


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_thr: float = 0.45) -> list[int]:
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        rest = order[1:]
        xx1 = np.maximum(boxes[i, 0], boxes[rest, 0])
        yy1 = np.maximum(boxes[i, 1], boxes[rest, 1])
        xx2 = np.minimum(boxes[i, 2], boxes[rest, 2])
        yy2 = np.minimum(boxes[i, 3], boxes[rest, 3])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        area_i = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
        area_r = (boxes[rest, 2] - boxes[rest, 0]) * (boxes[rest, 3] - boxes[rest, 1])
        iou = inter / np.maximum(area_i + area_r - inter, 1e-9)
        order = rest[iou <= iou_thr]
    return keep


def detect_face(img: Image.Image, conf: float = 0.25, model: Path | None = None) -> dict:
    """返回最高分的目标框 {ok, box:[x1,y1,x2,y2], conf}，没有就是 ok=False。

    兼容两类输出：纯检测（通道 = 4 + 类别数）和分割（再多 32 个 mask 系数）。
    """
    path = Path(model or DEFAULT_FACE)
    if not path.is_file():
        return {"ok": False, "reason": "no_model"}
    sess = _session(path)
    x, ratio, px, py = _letterbox(img)
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0]
    pred = np.squeeze(out, 0).T            # (8400, 4+nc[+32])
    cols = pred.shape[1]
    if cols < 5:
        return {"ok": False, "reason": "bad_output"}
    nc = _n_classes(sess, cols)                     # 分割模型尾巴多 32 个 mask 系数
    scores = pred[:, 4:4 + nc].max(axis=1)
    mask = scores >= conf
    if not mask.any():
        return {"ok": False, "reason": "no_face"}
    cxcywh = pred[mask, :4]
    sc = scores[mask]
    xy = np.empty_like(cxcywh)
    xy[:, 0] = cxcywh[:, 0] - cxcywh[:, 2] / 2
    xy[:, 1] = cxcywh[:, 1] - cxcywh[:, 3] / 2
    xy[:, 2] = cxcywh[:, 0] + cxcywh[:, 2] / 2
    xy[:, 3] = cxcywh[:, 1] + cxcywh[:, 3] / 2
    keep = _nms(xy, sc)
    if not keep:
        return {"ok": False, "reason": "no_face"}
    # 多个人物时取最大那一块（画面占比最大的角色），不是最高分的小脸
    areas = [(xy[k, 2] - xy[k, 0]) * (xy[k, 3] - xy[k, 1]) for k in keep]
    best = keep[int(np.argmax(areas))]
    b = xy[best]
    # 还原到原图坐标
    box = [(b[0] - px) / ratio, (b[1] - py) / ratio,
           (b[2] - px) / ratio, (b[3] - py) / ratio]
    return {"ok": True, "box": [round(float(v), 1) for v in box],
            "conf": round(float(sc[best]), 3)}


def head_box(face: list, size: tuple, up: float = 1.55, side: float = 0.32,
             down: float = 0.5) -> list:
    """由脸框外扩成头部框：往上多留头发，左右留一点耳朵/发梢，下面带一点脖子。"""
    x1, y1, x2, y2 = face
    w, h = max(1.0, x2 - x1), max(1.0, y2 - y1)
    W, H = size
    return [max(0, x1 - w * side), max(0, y1 - h * up),
            min(W, x2 + w * side), min(H, y2 + h * down)]


def _locate(img: Image.Image, cfg_char: dict) -> dict:
    """两级定位：先粗找「头+发」，再在这个框里找脸精确收紧；粗找失败就整图找人脸。"""
    conf = float(cfg_char.get("head_conf") or 0.25)
    head_p = Path(cfg_char.get("head_model") or DEFAULT_HEAD)
    face_p = Path(cfg_char.get("face_model") or DEFAULT_FACE)

    coarse = None
    try:
        r = detect_face(img, conf=conf, model=head_p)
        if r.get("ok"):
            coarse = dict(r, src="head")
    except Exception:  # noqa: BLE001
        pass

    if coarse:
        # 「头+发」框常把长马尾带到腰上：在框里找一次脸，用脸框重定位
        bx = [int(round(v)) for v in coarse["box"]]
        crop = img.crop((bx[0], bx[1], bx[2], bx[3]))
        try:
            f = detect_face(crop, conf=conf, model=face_p)
        except Exception:  # noqa: BLE001
            f = {"ok": False}
        if f.get("ok"):
            fb = head_box(f["box"], crop.size, up=1.25, side=0.55, down=0.4)
            return {"ok": True, "conf": f.get("conf"), "src": "head+face",
                    "box": [bx[0] + fb[0], bx[1] + fb[1],
                            bx[0] + fb[2], bx[1] + fb[3]]}
        return coarse

    try:
        r = detect_face(img, conf=conf, model=face_p)
        if r.get("ok"):
            return {"ok": True, "conf": r.get("conf"), "src": "face",
                    "box": head_box(r["box"], img.size)}
        return r
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"{type(e).__name__}: {e}"}


def crop_head(image_bytes: bytes, cfg: dict | None = None,
              out_side: int = 768) -> tuple[bytes, dict]:
    """字节进、裁好的头部图字节出。认不出就原样返回，meta 里写原因。"""
    c = ((cfg or {}).get("charid") or {})
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        return image_bytes, {"ok": False, "reason": f"读图失败：{e}"}

    h = hashlib.sha1(image_bytes).hexdigest()
    det = _CACHE.get(h)
    if det is None:
        det = _locate(img, c)
        _CACHE[h] = det
        if len(_CACHE) > 64:
            _CACHE.pop(next(iter(_CACHE)))

    if not det.get("ok"):
        reason = det.get("reason") or "no_face"
        msg = {"no_model": "没装人头模型", "no_face": "画面里没找到人头"}.get(reason, reason)
        return image_bytes, {"ok": False, "reason": msg}

    x1, y1, x2, y2 = [int(round(v)) for v in det["box"]]
    # 「头+发」的框常把长马尾一路带到腰上，按宽度掐一下高度，只留头
    w, h = x2 - x1, y2 - y1
    if w > 0 and h > w * 1.7:
        y2 = y1 + int(round(w * 1.7))
    if x2 - x1 < 8 or y2 - y1 < 8:
        return image_bytes, {"ok": False, "reason": "框太小"}
    crop = img.crop((x1, y1, x2, y2))
    # 补成方图再缩放，避免大模型把细长条当成整体比例
    side = max(crop.size)
    sq = Image.new("RGB", (side, side), (255, 255, 255))
    sq.paste(crop, ((side - crop.size[0]) // 2, (side - crop.size[1]) // 2))
    if side > out_side:
        sq = sq.resize((out_side, out_side), Image.LANCZOS)
    buf = io.BytesIO()
    sq.save(buf, format="PNG")
    return buf.getvalue(), {"ok": True, "box": [x1, y1, x2, y2],
                            "conf": det.get("conf"), "side": sq.size[0],
                            "src": det.get("src", "head"),
                            "expanded": bool(det.get("expanded"))}


def status(cfg: dict | None = None) -> dict:
    c = ((cfg or {}).get("charid") or {})
    head = Path(c.get("head_model") or DEFAULT_HEAD)
    face = Path(c.get("face_model") or DEFAULT_FACE)
    return {"head": str(head), "head_exists": head.is_file(),
            "face": str(face), "face_exists": face.is_file(),
            "enabled": bool(c.get("crop_head", True))}