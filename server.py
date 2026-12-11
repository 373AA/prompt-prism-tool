# -*- coding: utf-8 -*-
"""LuLu 棱镜本地工作台 —— HTTP 服务（默认 8792）。"""
from __future__ import annotations

import argparse
import base64
import json
import threading
import time
import traceback
import uuid
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from core import charid, env, keeper, llm, models, prompt, tagger

ROOT = Path(__file__).resolve().parent
CONF_PATH = ROOT / "config.json"
WEB_DIR = ROOT / "web"


def pack(*parts: str) -> str:
    """包内相对路径。分发包整个挪位置也不会失效。"""
    return str((ROOT.joinpath(*parts)).resolve())


DEFAULT_CONF = {
    "port": 8792,
    "skill_dir": pack("rules", "lulu-prompt-prism"),
    "llama_exe": pack("bin", "llama-server.exe"),
    "model_roots": [pack("models")],
    "local_model": "",
    "local_mmproj": "",
    "local_model_name": "",
    "local": {"port": 8091, "ctx": 32768, "ngl": 99, "flash_attn": "on",
              "wait_sec": 180, "timeout_sec": 900,
              "extra_args": ["--jinja"], "ctx_max": 32768},
    "api": {"base_url": "", "key": "", "model": "", "timeout_sec": 300},
    "backend": "local",
    "target": "anima",
    "temperature": 0.3,
    "max_tokens": 4000,
    "chat_template_kwargs": {"enable_thinking": False},
    "auto_unload": True,
    "env": {"wizard": True,                       # 缺东西时首次启动弹向导
            "pip_index": "https://pypi.tuna.tsinghua.edu.cn/simple",
            "hf_base": "https://hf-mirror.com",
            "gh_proxy": "https://gh-proxy.com/",
            "proxy": ""},                         # 留空则自动探测 7897/7890 等本地代理
    "charid": {"source": "api",
               "crop_head": True, "head_conf": 0.25,
               "model": "doubao-seed-1-6-vision-250815",
               "base_url": "https://ark.cn-beijing.volces.com/api/v3"},
    "tagger": {"model": "", "model2": "", "threshold": 0.35, "threshold2": None,
               "char_threshold": 0.85,
               "limit": 60, "auto": True, "pure": False,
               "mode": "serial", "consensus_only": True, "char_api": True},
}

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
LAST: dict = {}
CONF_LOCK = threading.Lock()


def _heal_paths(c: dict) -> dict:
    """配置里的绝对路径失效时（换机器、把包挪了位置），回落包内同名位置。"""
    if not Path(c.get("skill_dir") or "").is_dir():
        rules = ROOT / "rules"
        if rules.is_dir():
            hit = next((d for d in rules.iterdir() if (d / "SKILL.md").exists()), None)
            if hit:
                c["skill_dir"] = str(hit)
    if not Path(c.get("llama_exe") or "").is_file():
        exe = ROOT / "bin" / "llama-server.exe"
        if exe.is_file():
            c["llama_exe"] = str(exe)
    roots = [r for r in (c.get("model_roots") or []) if Path(r).is_dir()]
    if not roots and (ROOT / "models").is_dir():
        roots = [str(ROOT / "models")]
    if roots:
        c["model_roots"] = roots
    if c.get("local_model") and not Path(c["local_model"]).is_file():
        c["local_model"] = ""
        c["local_mmproj"] = ""
        c["local_model_name"] = ""
    # 模型在、但配套 mmproj 掉了：会导致「看图时说不支持图片输入」，
    # 这里按文件重新配对一次，配不上就明确清空，别留个假路径
    if c.get("local_model") and not Path(c.get("local_mmproj") or "").is_file():
        hit = next((m for m in models.scan(c.get("model_roots") or [])
                    if m.get("file") == c["local_model"]), None)
        c["local_mmproj"] = (hit.get("mmproj") or "") if hit else ""
    return c


def load_conf() -> dict:
    if CONF_PATH.exists():
        try:
            c = json.loads(CONF_PATH.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            c = {}
    else:
        c = {}
    merged = json.loads(json.dumps(DEFAULT_CONF))
    for k, v in (c or {}).items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k].update(v)
        else:
            merged[k] = v
    if not merged.get("local_model"):
        found = models.scan(merged.get("model_roots") or [])
        # 默认挑"能看图、体积又不至于把 16G 显存顶满"的那个
        cand = [m for m in found if m["vision"] and m["size_gb"] >= 6]
        pick = (min(cand, key=lambda m: m["size_gb"]) if cand
                else next((m for m in found if m["vision"]), found[0] if found else None))
        if pick:
            merged["local_model"] = pick["file"]
            merged["local_mmproj"] = pick["mmproj"]
            merged["local_model_name"] = pick["name"]
    tg = merged.setdefault("tagger", {})
    raw_tg = (c or {}).get("tagger") or {}
    if "mode" not in raw_tg and "multi" in raw_tg:  # 老配置只有 multi
        tg["mode"] = "parallel" if raw_tg["multi"] else "single"
    if tg.get("mode") not in ("single", "serial", "parallel"):
        tg["mode"] = "single"
    if not tg.get("model"):
        pool = tagger.scan()
        if pool:
            tg["model"] = pool[0]["id"]
    return _heal_paths(merged)


def tagger_of(cfg: dict) -> dict | None:
    pool = tagger.scan()
    want = (cfg.get("tagger") or {}).get("model") or ""
    for m in pool:
        if m["id"] == want:
            return m
    return pool[0] if pool else None


def taggers_for(cfg: dict) -> list[dict]:
    """单模型只返回选中的那个；双模型返回「主模型 + 第二模型」。

    第二模型没选、选成同一个、或那个权重已经不在了，就自动换一个不同的顶上。
    """
    pool = tagger.scan()
    if not pool:
        return []
    tg = cfg.get("tagger") or {}
    one = tagger_of(cfg)
    if not one:
        one = pool[0]

    def put(m: dict, key: str, val) -> dict:
        """把配置里的阈值挂到模型身上，双模型各用各的。"""
        m = dict(m)
        if val not in (None, ""):
            try:
                m["threshold"] = float(val)
            except (TypeError, ValueError):
                pass
        return m

    one = put(one, "threshold", tg.get("threshold"))
    if tg.get("mode") not in ("serial", "parallel"):
        return [one]
    want2 = (tg.get("model2") or "").strip()
    two = next((m for m in pool if m["id"] == want2), None) if want2 else None
    if two is None or two["id"] == one["id"]:
        two = next((m for m in pool if m["id"] != one["id"]), None)
    if not two:
        return [one]
    return [one, put(two, "threshold", tg.get("threshold2"))]


def save_conf(c: dict) -> None:
    with CONF_LOCK:
        CONF_PATH.write_text(json.dumps(c, ensure_ascii=False, indent=2), "utf-8")


def server_of(c: dict) -> llm.LocalServer:
    return llm.LocalServer(c)


def mask(key: str) -> str:
    if not key:
        return ""
    return key[:4] + "*" * max(0, len(key) - 8) + key[-4:] if len(key) > 8 else "*" * len(key)


def _put_char_first(tags: list, tag: str, score: float = 0.0) -> list:
    """把角色标签提到最前。本地已有同名项时合并分数与来源，不新增重复项。"""
    k = str(tag).lower().replace(" ", "_")
    hit = next((t for t in tags if str(t.get("tag", "")).lower().replace(" ", "_") == k), None)
    if hit is not None:
        tags.remove(hit)
        hit["score"] = max(float(hit.get("score") or 0), float(score or 0))
        hit["status"] = "api"
        hit["src"] = list(dict.fromkeys(list(hit.get("src") or []) + ["API 大模型"]))
        tags.insert(0, hit)
    else:
        tags.insert(0, {"tag": tag, "score": float(score or 0), "category": 4,
                        "src": ["API 大模型"], "hits": 1, "status": "api", "dropped": False})
    return tags


def data_url_bytes(s: str) -> bytes:
    """data:image/png;base64,xxxx -> 原始字节。"""
    if "," in s and s.strip().lower().startswith("data:"):
        s = s.split(",", 1)[1]
    return base64.b64decode(s)


# ---------------------------------------------------------------- 任务
def run_job(job_id: str, req: dict) -> None:
    job = JOBS[job_id]
    t0 = job["t0"]

    def stage(s: str):
        job["stage"] = s
        job["log"].append(f"[{time.time()-t0:5.1f}s] {s}")

    try:
        cfg = load_conf()
        target = req.get("target") or cfg.get("target") or "anima"
        mode = req.get("mode") or "mode2"
        images = [x for x in (req.get("images") or []) if x]
        backend = req.get("backend") or cfg.get("backend") or "local"

        stage("拼装规则")
        system = prompt.build_system(cfg.get("skill_dir", ""), target)

        meta_text = (req.get("meta") or "").strip()
        tconf = cfg.get("tagger") or {}
        used_tagger = None
        meta_src = "tagger" if req.get("meta_source") == "tagger" else "raw"
        pure = bool(tconf.get("pure"))
        if pure:
            job["log"].append("纯大模型：跳过标签反推，图直接进视觉模型")
        # 没有原始提示词/元数据时，先用反推模型给一版 booru 标签当候选参考
        if (not meta_text and images and mode != "mode3"
                and tconf.get("auto", True) and not pure):
            try:
                picks = taggers_for(cfg)
                if picks:
                    names = " + ".join(tagger._short(m["name"]) for m in picks)
                    stage(f"反推补标签（{names}）")
                    keeper.save(data_url_bytes(images[0]), "run")   # 反推用的图留一份
                    tr = tagger.infer_multi(picks, data_url_bytes(images[0]),
                                            None, tconf.get("char_threshold"),
                                            int(tconf.get("limit") or 60),
                                            serial=(tconf.get("mode") == "serial"),
                                            consensus_only=bool(tconf.get("consensus_only")))
                    meta_text = tr["text"]
                    used_tagger = {"model": tr["model"], "ms": tr["ms"],
                                   "count": tr["count"],
                                   "kept": tr.get("kept"),
                                   "dropped": len(tr.get("dropped") or []),
                                   "dropped_tags": [t["tag"] for t in (tr.get("dropped") or [])],
                                   "consensus": tr.get("consensus"),
                                   "threshold": tr.get("threshold"),
                                   "threshold2": tr.get("threshold2"),
                                   "models": tr.get("models"),
                                   "run_mode": tr.get("run_mode"),
                                   "consensus_only": tr.get("consensus_only"),
                                   "text": tr["text"]}
                    meta_src = "tagger"
                    # 角色名：和「纯反推」页同一套读取（tagger 的 category=4 → API 大模型兜底）
                    try:
                        char = charid.pick(
                            tr.get("tags") or [], data_url_bytes(images[0]),
                            char_min=float(tconf.get("char_min") or 0.5),
                            use_api=bool(req.get("char_api", tconf.get("char_api", True))),
                            cfg=cfg)
                    except Exception as e:  # noqa: BLE001
                        char = {"from": "none", "tag": "", "confidence": 0,
                                "candidates": [], "available": False,
                                "character": "", "work": "",
                                "api_err": f"{type(e).__name__}: {e}"}
                    job["char"] = char
                    _an = req.get("anchor") or {}
                    _swap = (bool((_an.get("trigger") or "").strip()
                                  or (_an.get("character") or "").strip())
                             and (_an.get("scope") or "").strip() != "只换衣保原脸")
                    if char.get("tag"):
                        if _swap:
                            # 锚定要换身份：识别出的原角色只能当参考，不能顶到标签串最前面
                            job["log"].append(
                                f"角色：原图识别为 {char['tag']}（来自 {char['from']}），"
                                "但已启用换身份锚定，只作为参考，不写入候选标签首位")
                        else:
                            tr["tags"] = _put_char_first(tr["tags"], char["tag"],
                                                         char.get("confidence") or 0)
                            meta_text = ", ".join(t["tag"] for t in tr["tags"] if not t.get("dropped"))
                            used_tagger["text"] = meta_text
                            used_tagger["char"] = char
                            job["log"].append(
                                f"角色：{char['tag']}（来自 {char['from']}"
                                + (f" / {char['work']}" if char.get("work") else "")
                                + f" / {char.get('confidence')}）")
                    else:
                        job["log"].append("角色：未识别，标记为空"
                                          + (f"（{char.get('api_err')}）" if char.get("api_err") else ""))
                    extra = f"（{tr['consensus']} 个共识）" if tr.get("consensus") is not None else ""
                    if tr.get("dropped"):
                        extra += f" / 只喂共识，丢弃 {len(tr['dropped'])} 条"
                    job["log"].append(
                        f"{names} {tr.get('run_mode')} 反推 {tr['count']} 个标签{extra} / {tr['ms']} ms → 作为候选标签")
            except Exception as e:  # noqa: BLE001
                job["log"].append(f"反推失败，退回纯图模式：{type(e).__name__}: {e}")

        # 锚定只在最后单独跑一轮：第一轮照常按原图反推，先把画面事实拿准
        anchor_req = req.get("anchor") or {}
        anchor_on = prompt.anchor_active(anchor_req)
        first_anchor = {} if anchor_on else anchor_req
        if anchor_on:
            job["log"].append("锚定已启用：第一轮照常反推，最后单独跑一轮替换")

        user_text = prompt.build_user(
            mode if mode != "mode1" or (meta_text and meta_src == "raw") else "mode2",
            target,
            meta=meta_text,
            prev_en=req.get("prev_en") or "",
            anchor=first_anchor,
            n_images=len(images),
            meta_src=meta_src,
            consensus_only=bool(tconf.get("consensus_only")) and meta_src == "tagger",
            char=job.get("char") or {},
        )
        if mode == "mode3":
            user_text = prompt.build_user("mode3", target, prev_en=req.get("prev_en") or "",
                                          anchor=first_anchor, n_images=len(images))
        messages = prompt.build_messages(system, user_text, images)
        job["log"].append(f"system {len(system)} 字符 / 图片 {len(images)} 张 / 后端 {backend}")

        srv = server_of(cfg)
        if backend == "local":
            stage("等本地模型")
            if not srv.ready():
                ok, msg = srv.start()
                job["log"].append(msg)
                if not ok:
                    raise RuntimeError(msg)
            base_url, key, model_name = srv.base, "", "local"
        else:
            api = cfg.get("api") or {}
            if not (api.get("base_url") or "").strip():
                raise RuntimeError("还没填 API 地址，去设置里填 base_url 和 key")
            base_url, key = api["base_url"], api.get("key") or ""
            model_name = api.get("model") or ""

        stage("模型生成中")
        tick = {"n": 0}

        def on_delta(piece: str):
            buf = job["partial"] + piece
            job["partial"] = buf[-8000:]
            tick["n"] += len(piece)
            if tick["n"] % 200 < len(piece):
                job["log"].append(f"已生成 {len(buf)} 字")

        out = llm.chat_stream(base_url, key, model_name, messages, cfg, on_delta)

        stage("拆结果")
        res = prompt.extract(out["text"])
        res.update({
            "tokens": out.get("tokens"),
            "prompt_tokens": out.get("prompt_tokens"),
            "finish": out.get("finish"),
            "target": target,
            "target_label": prompt.TARGETS[target]["label"],
            "backend": backend,
            "model": (cfg.get("local_model_name") if backend == "local"
                      else (cfg.get("api") or {}).get("model")),
            "mode": mode,
            "tagger": used_tagger,
            "char": job.get("char"),
            "pure": pure,
            "meta_used": meta_text,
        })
        if not res["prompt"]:
            job["warnings"].append("没从输出里提到第 8 段代码块，看原始输出")

        # 锚定放到最后单独跑一轮：第二轮只做身份/服装替换
        if anchor_on and res.get("prompt"):
            try:
                stage("按锚定替换")
                stage1 = res["prompt"]
                swap_user = prompt.build_swap(target, stage1, anchor_req, n_images=len(images))
                swap_msgs = prompt.build_messages(prompt.SWAP_SYSTEM, swap_user, images[:1])
                job["log"].append(f"第二轮：只做锚定替换（第一轮 {len(stage1)} 字）")
                out2 = llm.chat_stream(base_url, key, model_name, swap_msgs, cfg, on_delta)
                new_en = prompt.extract_swap(out2["text"])
                if new_en:
                    res["prompt_stage1"] = stage1
                    res["prompt"] = new_en
                    res["anchor_applied"] = True
                    job["log"].append(f"替换完成：{len(stage1)} → {len(new_en)} 字")
                else:
                    job["warnings"].append("第二轮没解析出英文，保留第一轮结果")
            except Exception as e:  # noqa: BLE001
                job["warnings"].append(f"锚定替换失败，保留第一轮：{type(e).__name__}: {e}")
                job["log"].append("!! 第二轮失败：" + traceback.format_exc(limit=2))

        job["result"] = res
        job["stage"] = "完成"
        job["status"] = "done"
        job["elapsed"] = round(time.time() - t0, 1)
        LAST.clear()
        LAST.update({"result": res, "warnings": job["warnings"],
                     "elapsed": job["elapsed"], "req": req})
        if backend == "local" and cfg.get("auto_unload", True) and not req.get("keep"):
            job["log"].append(srv.stop())

    except Exception as e:  # noqa: BLE001
        job["status"] = "error"
        job["stage"] = "失败"
        job["error"] = f"{type(e).__name__}: {e}"
        job["log"].append("!! " + job["error"])
        job["log"].append(traceback.format_exc(limit=3))
    finally:
        job["finished_at"] = time.time()


# ---------------------------------------------------------------- HTTP
class Handler(SimpleHTTPRequestHandler):
    server_version = "PromptPrism/1.1"

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, code: int = 200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path: Path, ctype: str):
        if not path.exists():
            return self._json({"error": "not found"}, 404)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    # -------------------------------------------------- GET
    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        q = parse_qs(u.query)

        if path in ("/", "/index.html"):
            return self._file(WEB_DIR / "index.html", "text/html; charset=utf-8")

        if path == "/api/state":
            cfg = load_conf()
            found = models.scan(cfg.get("model_roots") or [])
            srv = server_of(cfg)
            api = cfg.get("api") or {}
            skill = Path(cfg.get("skill_dir", ""))
            tg = cfg.get("tagger") or {}
            tpool = tagger.scan()
            return self._json({
                "backend": cfg.get("backend"),
                "target": cfg.get("target"),
                "targets": [{"id": k, "label": v["label"], "kind": v["kind"]}
                            for k, v in prompt.TARGETS.items()],
                "models": found,
                "local": {
                    "model": cfg.get("local_model"),
                    "mmproj": cfg.get("local_mmproj"),
                    "name": cfg.get("local_model_name"),
                    "exe": cfg.get("llama_exe"),
                    "exe_ok": Path(cfg.get("llama_exe") or "").exists(),
                    "port": cfg.get("local", {}).get("port"),
                    "ctx": cfg.get("local", {}).get("ctx"),
                    "ready": srv.ready(),
                    "running": srv.running(),
                },
                "api": {
                    "base_url": api.get("base_url", ""),
                    "model": api.get("model", ""),
                    "key_masked": mask(api.get("key", "")),
                    "has_key": bool(api.get("key")),
                },
                "skill": {
                    "dir": cfg.get("skill_dir"),
                    "ok": (skill / "SKILL.md").exists(),
                },
                "auto_unload": cfg.get("auto_unload", True),
                "taggers": tpool,
                "tagger": {
                    "model": tg.get("model") or (tpool[0]["id"] if tpool else ""),
                    "model2": tg.get("model2", ""),
                    "threshold": tg.get("threshold", 0.35),
                    "char_threshold": tg.get("char_threshold", 0.85),
                    "limit": tg.get("limit", 60),
                    "auto": tg.get("auto", True),
                    "pure": bool(tg.get("pure")),
                    "mode": tg.get("mode", "single"),
                    "consensus_only": tg.get("consensus_only", False),
                    "char_api": tg.get("char_api", True),
                },
            })

        if path == "/api/progress":
            jid = (q.get("id") or [""])[0]
            job = JOBS.get(jid)
            if not job:
                return self._json({"error": "任务不存在"}, 404)
            return self._json({
                "status": job["status"], "stage": job["stage"],
                "log": job.get("log", [])[-80:],
                "partial": job.get("partial", ""),
                "error": job.get("error"),
                "warnings": job.get("warnings", []),
                "elapsed": job.get("elapsed", 0),
                "result": job.get("result"),
            })

        if path == "/api/last":
            return self._json(LAST or {})

        if path == "/api/charid/status":
            cfg = load_conf()
            d = charid.status(cfg)
            try:
                from core import headdet
                d["crop"] = headdet.status(cfg)
            except Exception:  # noqa: BLE001
                d["crop"] = {"enabled": False}
            return self._json(d)

        if path == "/api/env":
            cfg = load_conf()
            d = env.snapshot(cfg)
            d["output"] = keeper.where()      # 反推原图的留档目录（今天）
            return self._json(d)

        if path == "/api/env/catalog":
            cfg = load_conf()
            return self._json({"items": env.catalog(cfg)})

        if path == "/api/env/task":
            tid = (q.get("id") or [""])[0]
            t = env.task_status(tid)
            if not t:
                return self._json({"error": "任务不存在"}, 404)
            return self._json(t)

        return self._json({"error": "not found"}, 404)

    # -------------------------------------------------- POST
    def do_POST(self):
        u = urlparse(self.path)
        path = u.path

        if path == "/api/run":
            body = self._body()
            images = [x for x in (body.get("images") or []) if x]
            mode = (body.get("mode") or "mode2").lower()
            if mode in ("mode1", "mode2") and not images:
                return self._json({"error": "先放一张原图"}, 400)
            if mode == "mode3" and len(images) < 2:
                return self._json({"error": "Mode 3 要两张图：图1原图、图2成品"}, 400)
            jid = uuid.uuid4().hex[:12]
            JOBS[jid] = {"id": jid, "status": "running", "stage": "排队",
                         "log": [], "t0": time.time(), "result": None,
                         "error": None, "warnings": [], "partial": ""}
            threading.Thread(target=run_job, daemon=True, args=(jid, body)).start()
            return self._json({"job": jid})

        if path == "/api/config":
            body = self._body()
            cfg = load_conf()
            for k in ("backend", "target", "local_model", "local_mmproj",
                      "local_model_name", "skill_dir", "auto_unload",
                      "temperature", "max_tokens"):
                if k in body and body[k] is not None:
                    cfg[k] = body[k]
            if "local" in body and isinstance(body["local"], dict):
                cfg.setdefault("local", {}).update(body["local"])
            if "api" in body and isinstance(body["api"], dict):
                a = cfg.setdefault("api", {})
                for k, v in body["api"].items():
                    if k == "key" and v == "__keep__":
                        continue
                    a[k] = v
            if "tagger" in body and isinstance(body["tagger"], dict):
                cfg.setdefault("tagger", {}).update(body["tagger"])
            if "charid" in body and isinstance(body["charid"], dict):
                # key 不落 config，单独走 /api/charid/key 写本地凭据文件
                c = cfg.setdefault("charid", {})
                for k, v in body["charid"].items():
                    if k != "key":
                        c[k] = v
            save_conf(cfg)
            return self._json({"ok": True})

        if path == "/api/charid/key":
            body = self._body()
            return self._json(charid.save_key(body.get("key") or ""))

        if path == "/api/charid/test":
            body = self._body()
            r = charid.ping(load_conf(), body.get("key") or "",
                            body.get("base_url") or "", body.get("model") or "")
            return self._json(r)

        if path == "/api/output/reveal":
            return self._json(keeper.reveal())

        if path == "/api/model":
            body = self._body()
            cfg = load_conf()
            srv = server_of(cfg)
            act = (body.get("action") or "").lower()
            if act == "start":
                ok, msg = srv.start()
                return self._json({"ok": ok, "msg": msg, "ready": srv.ready()})
            if act == "stop":
                return self._json({"ok": True, "msg": srv.stop(), "ready": srv.ready()})
            return self._json({"ok": srv.ready(), "msg": "在跑" if srv.ready() else "没在跑"})

        if path == "/api/api/test":
            body = self._body()
            cfg = load_conf()
            a = dict(cfg.get("api") or {})
            if body.get("base_url"):
                a["base_url"] = body["base_url"]
            if body.get("model"):
                a["model"] = body["model"]
            if body.get("key") and body["key"] != "__keep__":
                a["key"] = body["key"]
            if not (a.get("base_url") or "").strip():
                return self._json({"ok": False, "msg": "先填接口地址"})
            msgs = [{"role": "user", "content": "只回两个字：可用"}]
            t0 = time.time()
            try:
                out = llm.chat_stream(a["base_url"], a.get("key") or "",
                                      a.get("model") or "", msgs,
                                      {"max_tokens": 32, "temperature": 0, "timeout_sec": 90})
                return self._json({"ok": True, "ms": int((time.time()-t0)*1000),
                                   "reply": (out.get("text") or "")[:80]})
            except Exception as e:  # noqa: BLE001
                return self._json({"ok": False, "msg": f"{type(e).__name__}: {e}"})

        if path == "/api/tagger":
            body = self._body()
            cfg = load_conf()
            tconf = cfg.get("tagger") or {}
            pool = tagger.scan()
            if not pool:
                return self._json({"ok": False, "error": "没找到反推模型"}, 400)
            img = body.get("image") or ""
            if not img:
                return self._json({"ok": False, "error": "先放一张图"}, 400)

            multi = body.get("multi")
            run_mode = (body.get("run_mode") or "").strip().lower()
            if run_mode not in ("single", "serial", "parallel"):
                if multi is not None:  # 老参数兼容
                    run_mode = "parallel" if multi else "single"
                else:
                    run_mode = tconf.get("mode", "single")
            if run_mode in ("serial", "parallel"):
                picks = taggers_for({"tagger": {
                    **(cfg.get("tagger") or {}),
                    "mode": run_mode,
                    "model": body.get("model") or tconf.get("model") or "",
                    "model2": body.get("model2") or tconf.get("model2") or "",
                }})
            else:
                want = body.get("model") or tconf.get("model")
                one = next((m for m in pool if m["id"] == want), pool[0])
                picks = [one]
            if not picks:
                return self._json({"ok": False, "error": "没选中可用的反推模型"}, 400)
            cond = body.get("consensus_only")
            cond = bool(tconf.get("consensus_only")) if cond is None else bool(cond)
            keeper.save(data_url_bytes(img), "tagger")   # 反推用的图留一份
            try:
                def _f(v, d):
                    return float(v) if v not in (None, "") else d

                # 没显式传就用配置里的值，保证 /api/tagger 与 /api/run 结果一致
                th = _f(body.get("threshold"), _f(tconf.get("threshold"), 0.35))
                th2 = _f(body.get("threshold2"), tconf.get("threshold2"))
                cth = _f(body.get("char_threshold"), _f(tconf.get("char_threshold"), 0.85))
                picks = [dict(p) for p in picks]
                picks[0]["threshold"] = th
                if len(picks) > 1 and th2 not in (None, ""):
                    picks[1]["threshold"] = float(th2)
                r = tagger.infer_multi(
                    picks, data_url_bytes(img), None, cth,
                    int(body.get("limit") or tconf.get("limit") or 60),
                    serial=(run_mode == "serial"),
                    consensus_only=cond)
                return self._json(r)
            except Exception as e:  # noqa: BLE001
                return self._json({"ok": False, "error": f"{type(e).__name__}: {e}"}, 500)

        if path == "/api/pure/tag":
            body = self._body()
            cfg = load_conf()
            img = body.get("image") or ""
            if not img:
                return self._json({"ok": False, "error": "先放一张图"}, 400)
            pool = tagger.scan()
            if not pool:
                return self._json({"ok": False, "error": "没找到反推模型"}, 400)

            tconf = cfg.get("tagger") or {}
            run_mode = (body.get("run_mode") or tconf.get("mode") or "single").lower()
            if run_mode not in ("single", "serial", "parallel"):
                run_mode = "single"
            if run_mode in ("serial", "parallel"):
                picks = taggers_for({"tagger": {
                    **(tconf), "mode": run_mode,
                    "model": body.get("model") or tconf.get("model") or "",
                    "model2": body.get("model2") or tconf.get("model2") or ""}})
            else:
                want = body.get("model") or tconf.get("model")
                picks = [next((m for m in pool if m["id"] == want), pool[0])]
            if not picks:
                return self._json({"ok": False, "error": "没选中可用的反推模型"}, 400)

            def _f(v, d):
                return float(v) if v not in (None, "") else d

            th = _f(body.get("threshold"), _f(tconf.get("threshold"), 0.35))
            cth = _f(body.get("char_threshold"), _f(tconf.get("char_threshold"), 0.85))
            char_min = _f(body.get("char_min"), 0.5)      # 低于这个分就当没认出角色
            use_api = body.get("char_api")
            use_api = True if use_api is None else bool(use_api)
            raw = data_url_bytes(img)
            keeper.save(raw, "pure")   # 反推用的图留一份
            picks = [dict(p) for p in picks]
            picks[0]["threshold"] = th
            t0 = time.time()
            try:
                r = tagger.infer_multi(
                    picks, raw, None, cth,
                    int(body.get("limit") or tconf.get("limit") or 60),
                    serial=(run_mode == "serial"),
                    consensus_only=bool(body.get("consensus_only")))
            except Exception as e:  # noqa: BLE001
                return self._json({"ok": False, "error": f"{type(e).__name__}: {e}"}, 500)

            tags = [dict(t) for t in r["tags"]]
            # 角色：与主链路共用 charid.pick，读不出就 from=none / tag=""，界面标空
            char = charid.pick(tags, raw, char_min=char_min, use_api=use_api, cfg=cfg)
            note = ""
            if char.get("from") in ("api", "doubao"):
                tags = _put_char_first(tags, char["tag"], char.get("confidence") or 0)
            elif char.get("from") == "none":
                note = char.get("api_err") or "反推模型和 API 大模型都没认出角色，角色段留空"

            text = ", ".join(t["tag"] for t in tags if not t.get("dropped"))
            return self._json({
                "ok": True, "text": text, "tags": tags, "count": len(tags),
                "char": char, "note": note, "run_mode": run_mode,
                "models": [p["name"] for p in picks],
                "ms": int((time.time() - t0) * 1000),
            })

        if path == "/api/scan":
            cfg = load_conf()
            return self._json({"models": models.scan(cfg.get("model_roots") or [])})

        if path == "/api/env/install":
            body = self._body()
            what = (body.get("what") or "").strip()
            if not what:
                return self._json({"error": "没说装什么"}, 400)
            cfg = load_conf()
            tid = env.start_install(cfg, what)
            return self._json({"ok": True, "task": tid})

        return self._json({"error": "not found"}, 404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    cfg = load_conf()
    if not CONF_PATH.exists():
        save_conf(cfg)
    port = args.port or int(cfg.get("port", 8792))

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"LuLu 棱镜工作台已启动：{url}")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n收工")


if __name__ == "__main__":
    main()