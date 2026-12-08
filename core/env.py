# -*- coding: utf-8 -*-
"""运行环境自检与补全。

分五块查：Python 依赖、llama-server、本地模型、反推权重、规则库。
缺的东西不硬下——pip 包直接装，运行体和模型列成清单，点了才下，带进度和续传。
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 国内直连 GitHub 常常只有几十 KB/s，本地代理能快两个数量级，所以优先走代理
_PROXY = None
_PROXY_CANDS = ("127.0.0.1:7897", "127.0.0.1:7890", "127.0.0.1:10809", "127.0.0.1:1080")


def proxy(cfg: dict | None = None) -> str:
    """显式配置 > 环境变量 > 探测常见本地代理端口；都没有就返回空（直连）。"""
    global _PROXY
    if _PROXY is not None:
        return _PROXY
    p = ((cfg or {}).get("env") or {}).get("proxy") or ""
    if not p:
        p = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or ""
    if not p:
        for cand in _PROXY_CANDS:
            try:
                host, port = cand.rsplit(":", 1)
                with socket.create_connection((host, int(port)), timeout=0.4):
                    p = "http://" + cand
                    break
            except OSError:
                continue
    _PROXY = p
    return p


def _open(req, timeout: float, cfg: dict | None = None):
    p = proxy(cfg)
    if p:
        op = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": p, "https": p}))
        return op.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)

# 只有这三个是第三方包，缺了不影响「纯大模型」档，只影响标签反推
DEPS = [
    {"module": "numpy", "pkg": "numpy", "label": "numpy", "why": "反推时的数组运算"},
    {"module": "onnxruntime", "pkg": "onnxruntime", "label": "onnxruntime", "why": "跑 booru 标签反推"},
    {"module": "PIL", "pkg": "Pillow", "label": "Pillow", "why": "读图、缩放、补边"},
]

HF_BASE = "https://hf-mirror.com"
GH_PROXY = "https://gh-proxy.com/"

# 推荐下载清单。模型挑的是能配 mmproj 的视觉模型，tagger 跟本机用的同一套。
MODELS = [
    {"id": "model_qwen3vl", "file": "Qwen3VL-8B-Instruct-Q4_K_M.gguf",
     "repo": "Qwen/Qwen3-VL-8B-Instruct-GGUF", "size": 4792 * 2 ** 20,
     "label": "Qwen3-VL-8B-Instruct Q4_K_M", "short": "Qwen3-VL-8B", "kind": "model"},
    {"id": "mmproj_qwen3vl", "file": "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf",
     "repo": "Qwen/Qwen3-VL-8B-Instruct-GGUF", "size": 717 * 2 ** 20,
     "label": "mmproj（视觉投影）", "short": "mmproj", "kind": "model"},
]

TAGGERS = [
    {"id": "tagger_wd14", "repo": "SmilingWolf/wd-eva02-large-tagger-v3",
     "files": [("model.onnx", "wd-eva02-large-tagger-v3.onnx"),
               ("selected_tags.csv", "wd-eva02-large-tagger-v3.csv")],
     "size": 1202 * 2 ** 20, "label": "WD14 eva02-large", "short": "WD14", "kind": "tagger"},
    {"id": "tagger_pixai", "repo": "HentaiSL/pixai-tagger-v1.0-onnx-1008-672-336-ft",
     "files": [("448-ft/onnx/fp32.onnx", "pixai-tagger-v1.0-448.onnx"),
               ("448-ft/onnx/fp32.onnx.data", "fp32.onnx.data"),
               ("448-ft/onnx/config.json", "pixai-tagger-v1.0-448.config.json")],
     "size": 1846 * 2 ** 20, "label": "PixAI v1.0（448 fp32）", "short": "PixAI v1.0", "kind": "tagger"},
]

TASKS: dict[str, dict] = {}
_TLOCK = threading.Lock()


# ---------------------------------------------------------------- 检测

def _dep_state(d: dict) -> dict:
    ok = importlib.util.find_spec(d["module"]) is not None
    ver = ""
    if ok:
        try:
            ver = getattr(__import__(d["module"]), "__version__", "") or ""
        except Exception:
            ver = ""
    return {**d, "ok": ok, "version": ver}


def check_llama(cfg: dict) -> dict:
    bin_dir = ROOT / "bin"
    cand = Path(cfg.get("llama_exe") or (bin_dir / "llama-server.exe"))
    if not cand.is_file() and bin_dir.is_dir():
        hits = list(bin_dir.rglob("llama-server.exe"))
        if hits:
            cand = hits[0]
    return {"ok": cand.is_file(), "path": str(cand), "dir": str(bin_dir)}


def check_models(cfg: dict) -> dict:
    roots = [Path(r) for r in (cfg.get("model_roots") or []) if r]
    main, mm = [], []
    for r in roots:
        if not r.is_dir():
            continue
        for g in r.rglob("*.gguf"):
            (mm if "mmproj" in g.name.lower() else main).append(str(g))
    return {"ok": bool(main) and bool(mm), "count": len(main), "mmproj": len(mm),
            "roots": [str(r) for r in roots]}


def check_taggers() -> dict:
    try:
        from core import tagger  # 延迟导入，避免循环
        items = tagger.scan()
    except Exception as e:  # pragma: no cover
        return {"ok": False, "count": 0, "items": [], "error": str(e)}
    return {"ok": bool(items), "count": len(items),
            "items": [{"name": i["name"], "kind": i["kind"], "size_mb": i["size_mb"]} for i in items]}


def check_rules(cfg: dict) -> dict:
    d = Path(cfg.get("skill_dir") or (ROOT / "rules" / "lulu-prompt-prism"))
    return {"ok": (d / "SKILL.md").is_file(), "dir": str(d)}


def snapshot(cfg: dict) -> dict:
    deps = [_dep_state(d) for d in DEPS]
    llama = check_llama(cfg)
    models = check_models(cfg)
    taggers = check_taggers()
    rules = check_rules(cfg)
    api_ok = bool(((cfg.get("api") or {}).get("base_url") or "").strip())
    deps_ok = all(d["ok"] for d in deps)
    # 能出提示词的最低条件：规则在 + （本地模型齐 或 配了 API）
    ready = rules["ok"] and ((llama["ok"] and models["ok"]) or api_ok)
    return {
        "python": {"version": sys.version.split()[0], "exe": sys.executable,
                   "frozen": bool(getattr(sys, "frozen", False))},
        "deps": deps, "deps_ok": deps_ok,
        "llama": llama, "models": models, "taggers": taggers, "rules": rules,
        "api_ok": api_ok, "ready": ready,
        "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


# ---------------------------------------------------------------- 清单

def _installed(cfg: dict, item: dict) -> bool:
    if item["kind"] == "model":
        root = Path((cfg.get("model_roots") or [str(ROOT / "models")])[0])
        return (root / item["file"]).is_file()
    target = ROOT / "taggers"
    return all((target / dst).is_file() for _, dst in item["files"])


def catalog(cfg: dict) -> list[dict]:
    out = [
        {"id": "llama", "kind": "runtime", "label": "llama-server（Windows 预编译）",
         "desc": "自动挑 CUDA 12.4 / CPU 包，下完解压到 bin\\，约 350-750 MB",
         "size": 400 * 2 ** 20, "installed": check_llama(cfg)["ok"]},
        {"id": "deps", "kind": "pip", "label": "Python 依赖",
         "desc": "numpy + onnxruntime + Pillow，走 pip 直装",
         "size": 200 * 2 ** 20, "installed": all(d["ok"] for d in (_dep_state(x) for x in DEPS))},
    ]
    for m in MODELS + TAGGERS:
        out.append({"id": m["id"], "kind": m["kind"], "label": m["label"],
                    "short": m.get("short", m["label"]), "desc": m.get("repo", ""),
                    "size": m["size"], "installed": _installed(cfg, m)})
    return out


# ---------------------------------------------------------------- 任务

def _new_task(title: str) -> str:
    tid = f"env{int(time.time() * 1000) % 10 ** 8}"
    with _TLOCK:
        TASKS[tid] = {"id": tid, "title": title, "status": "running", "stage": "准备",
                      "done": 0, "total": 0, "speed": 0, "msg": "", "log": [],
                      "started": time.time()}
    return tid


def _upd(tid: str, **kw):
    with _TLOCK:
        t = TASKS.get(tid)
        if t:
            t.update(kw)


def _log(tid: str, line: str):
    with _TLOCK:
        t = TASKS.get(tid)
        if t:
            t["log"].append(line)
            t["log"] = t["log"][-120:]


def task_status(tid: str) -> dict | None:
    with _TLOCK:
        t = TASKS.get(tid)
        if not t:
            return None
        d = dict(t)
        if d["status"] == "running" and d["started"]:
            d["elapsed"] = round(time.time() - d["started"], 1)
        return d


def _download_one(url: str, dest: Path, tid: str, label: str = "") -> Path:
    """带续传和进度的单源下载。先写 .part，完成后改名。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    total = 0
    req = urllib.request.Request(url, headers={"User-Agent": "lulu-prism"})
    if have:
        req.add_header("Range", f"bytes={have}-")
    try:
        with _open(req, timeout=60) as r:
            if have and r.status != 206:      # 这个源不认 Range，只能从头来
                have = 0
            cl = int(r.headers.get("Content-Length") or 0)
            total = have + cl
            _upd(tid, total=total, done=have, stage=f"下载 {label or dest.name}")
            t0, last = time.time(), have
            base, t_start = have, time.time()
            with open(part, "ab" if have else "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    have += len(chunk)
                    now = time.time()
                    if now - t0 >= 0.5:
                        _upd(tid, done=have, speed=int((have - last) / (now - t0)))
                        t0, last = now, have
                    # 20 秒还跑不到 2 MB 的源直接放弃，交给下一个（多半是没走代理）
                    if now - t_start > 20 and (have - base) < 2 * 2 ** 20:
                        raise RuntimeError("源太慢（<100 KB/s），换下一个")
    except Exception as e:
        raise RuntimeError(f"{dest.name} 下载失败：{e}") from e
    _upd(tid, done=have, total=total or have, speed=0)
    if dest.exists():
        dest.unlink()
    part.rename(dest)
    return dest


def _download(urls, dest: Path, tid: str, label: str = "") -> Path:
    """按顺序试多个源（镜像挂了就换官方），只认第一个能跑的。"""
    if isinstance(urls, str):
        urls = [urls]
    err = None
    for u in urls:
        try:
            return _download_one(u, dest, tid, label)
        except Exception as e:  # noqa: BLE001
            err = e
            _log(tid, f"源不通，换下一个：{u[:70]}")
    raise RuntimeError(f"{dest.name} 下载失败：{err}")


def _pip_install(tid: str, pkgs: list[str], index: str = ""):
    # 不加 --upgrade：只补缺的，绝不悄悄升级用户环境里已有的包
    cmd = [sys.executable, "-m", "pip", "install", "--no-input", *pkgs]
    if index:
        cmd += ["-i", index]
    _upd(tid, stage="pip install")
    _log(tid, " ".join(cmd))
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for line in p.stdout:
        line = line.strip()
        if line:
            _log(tid, line)
    p.wait()
    if p.returncode != 0:
        raise RuntimeError(f"pip 退出码 {p.returncode}，看日志最后几行")
    _log(tid, "依赖安装完成")


def _resolve_llama_assets() -> tuple[str, list[str]]:
    """找最新一期带 Windows 二进制的 nightly，返回 (tag, [asset 名])。"""
    api = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=30"
    req = urllib.request.Request(api, headers={"User-Agent": "lulu-prism"})
    with _open(req, timeout=40) as r:
        rels = json.loads(r.read().decode("utf-8"))
    for rel in rels:
        names = [a["name"] for a in rel.get("assets", [])]
        if not any("win" in n for n in names):
            continue
        tag = rel["tag_name"]
        # 优先 CUDA 12.4（兼容面最广），退 CPU
        pick = [n for n in names if n.endswith("-win-cuda-12.4-x64.zip")]
        if not pick:
            pick = [n for n in names if n.endswith("-win-cpu-x64.zip")]
        if not pick:
            continue
        main = [n for n in pick if not n.startswith("cudart-")][0]
        chosen = [main]
        cudart = [n for n in names if n.startswith("cudart-") and "win-cuda-12.4" in n]
        if cudart and "cuda" in main:
            chosen.append(cudart[0])
        return tag, chosen
    raise RuntimeError("没在 GitHub 上找到可用的 Windows 包（网络或代理问题）")


def _install_llama(tid: str, gh_proxy: str):
    _upd(tid, stage="解析 latest nightly")
    tag, assets = _resolve_llama_assets()
    _log(tid, f"选中 {tag}: {', '.join(assets)}")
    bin_dir = ROOT / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / "runtime" / "_env_dl"
    tmp.mkdir(parents=True, exist_ok=True)
    for i, name in enumerate(assets):
        url = f"https://github.com/ggml-org/llama.cpp/releases/download/{tag}/{name}"
        urls = [url] + ([gh_proxy + url] if gh_proxy else [])
        zp = tmp / name
        _download(urls, zp, tid, f"{i + 1}/{len(assets)} {name}")
        _upd(tid, stage=f"解压 {name}")
        with zipfile.ZipFile(zp) as z:
            z.extractall(tmp / name[:6])
        zp.unlink(missing_ok=True)
    # 把 exe 和 dll 平铺进 bin\
    moved = 0
    for root, _, files in os.walk(tmp):
        for fn in files:
            if fn.lower().endswith((".exe", ".dll")):
                shutil.copy2(Path(root) / fn, bin_dir / fn)
                moved += 1
    _log(tid, f"已铺 {moved} 个文件到 bin\\")
    shutil.rmtree(tmp, ignore_errors=True)


def start_install(cfg: dict, what: str) -> str:
    env_cfg = cfg.get("env") or {}
    index = env_cfg.get("pip_index", "https://pypi.tuna.tsinghua.edu.cn/simple")
    hf = (env_cfg.get("hf_base") or HF_BASE).rstrip("/")
    gh = env_cfg.get("gh_proxy", GH_PROXY)
    proxy(cfg)      # 预热：把用哪个代理定下来，后面的下载和 API 都吃这个
    tid = _new_task(f"安装 {what}")

    def run():
        try:
            if what == "deps":
                miss = [d["pkg"] for d in DEPS if not _dep_state(d)["ok"]]
                if not miss:
                    _log(tid, "numpy / onnxruntime / Pillow 都已在，跳过")
                else:
                    _pip_install(tid, miss, index)
            elif what == "llama":
                _install_llama(tid, gh)
            else:
                item = next((x for x in MODELS + TAGGERS if x["id"] == what), None)
                if not item:
                    raise RuntimeError(f"未知的下载项 {what}")
                if item["kind"] == "model":
                    root = Path((cfg.get("model_roots") or [str(ROOT / "models")])[0])
                    urls = [f"{b}/{item['repo']}/resolve/main/{item['file']}"
                            for b in (hf, "https://huggingface.co")]
                    _download(urls, root / item["file"], tid, item["label"])
                else:
                    dst_dir = ROOT / "taggers"
                    for i, (src, dst) in enumerate(item["files"]):
                        urls = [f"{b}/{item['repo']}/resolve/main/{src}"
                                for b in (hf, "https://huggingface.co")]
                        _download(urls, dst_dir / dst, tid, f"{i + 1}/{len(item['files'])} {dst}")
                    # v1.0 的 config.json 顺手转成标签表，省得再去点一次
                    cfgj = dst_dir / "pixai-tagger-v1.0-448.config.json"
                    csvf = dst_dir / "pixai-tagger-v1.0-448.csv"
                    if cfgj.exists() and not csvf.exists():
                        try:
                            _csv_from_v1_config(cfgj, csvf)
                            _log(tid, "已从 config.json 生成标签表")
                        except Exception as e:
                            _log(tid, f"标签表生成失败（不影响下载）：{e}")
            _upd(tid, status="done", stage="完成", msg="")
        except Exception as e:
            _log(tid, f"失败：{e}")
            _upd(tid, status="error", msg=str(e))

    threading.Thread(target=run, daemon=True).start()
    return tid


def _csv_from_v1_config(cfg_path: Path, out_path: Path):
    import csv
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    tags, split = cfg["tags"], cfg["tags_split"]
    cat_map = {"general": 0, "copyright": 0, "character": 4, "style": 3, "meta": 3, "rating": 3}
    cats: list[int] = []
    for n, c in split:
        cats.extend([cat_map.get(n, 3)] * int(c))
    if len(cats) != len(tags):
        raise ValueError("tags_split 与 tags 长度不一致")
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "tag_id", "name", "category", "count", "ips"])
        for i, (t, c) in enumerate(zip(tags, cats)):
            w.writerow([i, "", t, c, "", "[]"])