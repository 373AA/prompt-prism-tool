# -*- coding: utf-8 -*-
"""把 ADetailer 的人头/人脸权重转成 ONNX，放到 models/detect/。

棱镜运行时只有 onnxruntime，没有 torch/ultralytics，所以这两个模型要先在
带 torch 的环境里（比如 Forge 的 python）导出一次：

    "D:\\...\\system\\python\\python.exe" scripts\\export_detect_models.py

默认读 Forge 的 models/adetailer 目录，导出后直接落到本项目的 models/detect/。
需要改路径就传参：
    python scripts/export_detect_models.py --ad-root X:\\...\\models\\adetailer
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "models" / "detect"

DEFAULT_AD_ROOT = Path(
    r"D:\002\sd-webui-forge-neo-v3.6.8\sd-webui-forge-neo-v3.6.8\webui\models\adetailer")

# (源文件, 目标文件名)
JOBS = [
    ("segm/Anzhc HeadHair seg y8m.pt", "headhair_y8m.onnx"),
    ("face_yolov8n.pt", "face_yolov8n.onnx"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ad-root", default=str(DEFAULT_AD_ROOT))
    ap.add_argument("--imgsz", type=int, default=640)
    a = ap.parse_args()

    try:
        from ultralytics import YOLO
    except Exception as e:  # noqa: BLE001
        print(f"没有 ultralytics，换个带 torch 的 python 跑：{e}")
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for rel, dst in JOBS:
        src = Path(a.ad_root) / rel
        if not src.is_file():
            print(f"[跳过] 找不到 {src}")
            continue
        print(f"[导出] {src.name} → {dst}")
        model = YOLO(str(src))
        onnx_path = model.export(format="onnx", imgsz=a.imgsz, opset=12,
                                 simplify=True, dynamic=False)
        shutil.copyfile(onnx_path, OUT_DIR / dst)
        print(f"        完成 {(OUT_DIR / dst).stat().st_size / 2 ** 20:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())