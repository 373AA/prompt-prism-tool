# -*- coding: utf-8 -*-
"""角色识别：反推模型认不出角色时，再问一次「API 大模型」补名字。

默认直接沿用 config.json 的 api 段（地址/Key/模型同一套，智谱 GLM、火山方舟、
任何 OpenAI 兼容端点都行），不用第二份凭证；charid.source 写成 "ark" 时才退回
旧的方舟专用通道（环境变量 ARK_API_KEY > 本地凭据文件 > config.charid）。

只干一件事——图进去，角色名出来。不参与提示词生成，也不碰其它链路。
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE = "https://ark.cn-beijing.volces.com/api/v3"
DEFAULT_MODEL = "doubao-seed-2-1-lite-260915"

# 本地凭据文件：放在项目目录之外，git 永远扫不到；没有这个文件就跳过
SECRET_FILES = [
    Path(r"E:\doubaozhuangyong\.secrets\ark.txt"),
    Path.home() / ".ark_key",
]


def _from_file() -> str:
    for p in SECRET_FILES:
        try:
            if p.is_file():
                for line in p.read_text(encoding="utf-8").splitlines():
                    s = line.strip()
                    if s and not s.startswith("#") and "=" in s:
                        s = s.split("=", 1)[1].strip().strip('"').strip("'")
                    if s and not s.startswith("#"):
                        return s
        except Exception:  # noqa: BLE001
            continue
    return ""

PROMPT = """你是动漫角色识别助手。看这张图，说出画面主体角色是谁。

只输出一行 JSON，不要 markdown 代码块，不要解释：
{"character":"角色英文名","tag":"danbooru 风格标签（全小写、空格换下划线）","work":"出自作品英文名","confidence":0.0}

规则：
- tag 必须是 danbooru / booru 站上能搜到的角色标签写法，比如 hatsune_miku、artoria_pendragon_(fate)
- 认不出或图里没有明确角色（原创角色、风景、物品特写）时，character 和 tag 都给空字符串，confidence 给 0
- 多人且都是知名角色时，只报画面占比最大的那个
- confidence 用 0 到 1 的小数，0.8 以上表示很确定
"""


def conf(cfg: dict | None = None) -> dict:
    """取角色识别要用的接口。

    默认沿用 config.json 的 api 段（和主链路同一套地址、Key、模型）；
    charid.source == "ark" 时才回退旧方舟通道，取值顺序：
    环境变量 > 本地凭据文件 > config.json 的 charid 段。
    """
    cfg = cfg or {}
    c = (cfg.get("charid") or {})
    a = (cfg.get("api") or {})
    mode = (c.get("source") or "api").strip().lower()

    if mode != "ark" and (a.get("model") or "").strip():
        key = (os.environ.get("PRISM_API_KEY") or a.get("key") or "").strip()
        base = (a.get("base_url") or DEFAULT_BASE).strip().rstrip("/")
        return {"key": key, "base": base, "model": a["model"].strip(),
                "enabled": bool(key), "src": "api", "mode": "api"}

    env_key = os.environ.get("ARK_API_KEY") or ""
    file_key = "" if env_key else _from_file()
    cfg_key = c.get("key") or ""
    key = env_key or file_key or cfg_key
    base = (os.environ.get("ARK_BASE_URL") or c.get("base_url") or DEFAULT_BASE).rstrip("/")
    model = os.environ.get("ARK_MODEL") or c.get("model") or DEFAULT_MODEL
    src = "env" if env_key else ("file" if file_key else ("config" if cfg_key else ""))
    return {"key": key, "base": base, "model": model,
            "enabled": bool(key), "src": src, "mode": "ark"}


def _fallback_proxy() -> str | None:
    try:
        from core import env
        return env.proxy(None) or None
    except Exception:  # noqa: BLE001
        return None


def _data_url(image_bytes: bytes, max_side: int = 1024, quality: int = 88) -> str:
    """压一下再发：原图动辄几 MB，缩到长边 1024 对认角色完全够用，还省 token。"""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        w, h = img.size
        if max(w, h) > max_side:
            k = max_side / max(w, h)
            img = img.resize((max(1, int(w * k)), max(1, int(h * k))), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        raw, mime = buf.getvalue(), "image/jpeg"
    except Exception:  # noqa: BLE001  Pillow 抽风就直接发原图
        raw, mime = image_bytes, "image/png"
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def _parse(text: str) -> dict:
    t = (text or "").strip()
    t = re.sub(r"</?(?:answer|output|result)>", "", t).strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S).strip()
    m = re.search(r"\{.*\}", t, flags=re.S)
    if m:
        t = m.group(0)
    try:
        d = json.loads(t)
    except Exception:  # noqa: BLE001
        return {"character": "", "tag": "", "work": "", "confidence": 0.0, "raw": text}
    tag = (d.get("tag") or "").strip().lower().replace(" ", "_")
    if not tag:
        ch = (d.get("character") or "").strip().lower().replace(" ", "_")
        tag = re.sub(r"[^a-z0-9_()\-]", "", ch)
    try:
        cf = float(d.get("confidence") or 0)
    except (TypeError, ValueError):
        cf = 0.0
    return {"character": (d.get("character") or "").strip(),
            "tag": tag, "work": (d.get("work") or "").strip(),
            "confidence": round(cf, 2), "raw": text}


def _http_msg(e) -> str:
    """把方舟的错误 JSON 压成一句人话，别把整段原始响应甩到界面上。"""
    try:
        raw = e.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return f"{e.code}"
    try:
        msg = json.loads(raw)["error"]["message"]
    except Exception:  # noqa: BLE001
        msg = raw
    msg = str(msg).split("Request id")[0].strip().rstrip(",")
    return f"{e.code}：{msg[:120]}"


def _strip_think(t: str) -> str:
    """思考型模型（GLM thinking 系）先吐一段推理，砍掉只留正文。"""
    cut = -1
    for m in ("end_of_thought>", "</" "think>"):
        i = t.find(m)
        if i != -1 and (cut == -1 or i < cut):
            cut = i + len(m)
    return t[cut:] if cut != -1 else t


def ask(image_bytes: bytes, cfg: dict | None = None, timeout: int = 45) -> dict:
    """返回 {ok, tag, character, work, confidence, model, ms, msg}。"""
    c = conf(cfg)
    if not c["enabled"]:
        return {"ok": False, "reason": "no_key",
                "msg": "API 那组没填 Key，角色识别跳过（其它标签照常出）"}

    # 先把人头裁出来再发：全身图里脸太小，模型认不准
    crop_meta: dict = {}
    payload = image_bytes
    if ((cfg or {}).get("charid") or {}).get("crop_head", True):
        try:
            from core import headdet
            payload, crop_meta = headdet.crop_head(image_bytes, cfg)
        except Exception as e:  # noqa: BLE001  裁切失败不影响主流程
            crop_meta = {"ok": False, "reason": f"{type(e).__name__}: {e}"}

    body = {
        "model": c["model"],
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": _data_url(payload)}},
                {"type": "text", "text": PROMPT},
            ],
        }],
        "temperature": 0.1,
        # 思考型模型会先花掉一部分 token 再出 JSON，留足余量
        "max_tokens": 600,
    }
    if any(w in c["model"] for w in ("vision", "seed", "glm")):
        body["thinking"] = {"type": "disabled"}   # 认角色不需要深度思考，关掉快很多
    req = urllib.request.Request(
        c["base"] + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + c["key"],
                 "User-Agent": "lulu-prism/1.1",
                 "Accept": "application/json"},
        method="POST")
    t0 = time.time()
    # 方舟是国内接口，默认直连——不能吃系统代理（实测走代理反而被断）。
    # 直连不通再问一次 env 探测到的本地代理，应付必须走代理的网络。
    def _op(proxy: str | None):
        if proxy:
            return urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))

    last = None
    tries: list = [None]
    fb = _fallback_proxy()
    if fb:
        tries.append(fb)
    for proxy in tries:
        try:
            with _op(proxy).open(req, timeout=timeout) as r:
                d = json.loads(r.read().decode())
            break
        except urllib.error.HTTPError as e:
            return {"ok": False, "reason": f"http_{e.code}",
                    "msg": "接口 " + _http_msg(e), "model": c["model"],
                    "crop": crop_meta}
        except Exception as e:  # noqa: BLE001
            last = e
            if not proxy:
                continue
            return {"ok": False, "reason": type(e).__name__,
                    "msg": f"连不上：{e}", "model": c["model"],
                    "crop": crop_meta}
    else:
        return {"ok": False, "reason": type(last).__name__,
                "msg": f"连不上：{last}", "model": c["model"],
                "crop": crop_meta}
    try:
        txt = d["choices"][0]["message"]["content"]
    except Exception:  # noqa: BLE001
        return {"ok": False, "reason": "bad_reply", "msg": str(d)[:300],
                "model": c["model"], "crop": crop_meta}
    out = _parse(_strip_think(txt if isinstance(txt, str) else str(txt)))
    out.update({"ok": bool(out["tag"]), "model": c["model"],
                "crop": crop_meta,
                "ms": int((time.time() - t0) * 1000)})
    if not out["tag"]:
        out.setdefault("msg", "大模型也没认出角色")
    return out


# original / oc 这类不是角色名，是「这图没出自任何作品」的意思，算没认出
FAKE_CHARS = {"original", "oc", "original_character", "artist_request"}


def pick(tags: list, image_bytes: bytes | None = None, char_min: float = 0.5,
         use_api: bool = True, cfg: dict | None = None) -> dict:
    """从 tagger 结果里取角色名，纯反推页和主链路共用同一套判断。

    本地 category==4 的最高分够 char_min 就直接用，不够才问 API 大模型；
    两边都给不出时 from="none"、tag=""，调用方据此标空——绝不编造角色名。
    返回 {from, tag, confidence, candidates, available, character, work, api_err, api_ms}
    """
    chars = [t for t in (tags or [])
             if t.get("category") == 4
             and str(t.get("tag", "")).lower().replace(" ", "_") not in FAKE_CHARS]
    best = max((float(t.get("score") or 0) for t in chars), default=0.0)
    c = conf(cfg or {})
    out = {"from": "local" if chars else "none",
           "tag": chars[0]["tag"] if chars else "",
           "confidence": round(best, 4),
           "candidates": [t["tag"] for t in chars[:3]],
           "available": c["enabled"],
           "character": "", "work": "", "api_err": "", "api_ms": 0,
           "dict": ""}
    if best >= char_min:
        return out
    if not use_api:
        out["api_err"] = "大模型识别已关闭"
        return out
    if not image_bytes:
        out["api_err"] = "没有图片数据，大模型那步跳过"
        return out
    g = ask(image_bytes, cfg)
    if g.get("ok"):
        tag, how = g["tag"], ""
        # 大模型写的 tag 不一定和站上一致，拿 danbooru 词典收敛一次（精确/别名/作品后缀/前缀）
        try:
            from core import chardict
            r = chardict.normalize(character=g.get("character") or "",
                                   tag=tag, work=g.get("work") or "")
            if r.get("tag"):
                tag, how = r["tag"], r["how"]
            else:
                how = r.get("how") or ""
        except Exception:  # noqa: BLE001  词典坏了不影响主链路
            how = ""
        out.update({"from": "api", "tag": tag,
                    "confidence": g.get("confidence") or 0.99,
                    "candidates": [tag],
                    "character": g.get("character") or "",
                    "work": g.get("work") or "",
                    "api_ms": g.get("ms") or 0,
                    "crop": g.get("crop") or {},
                    "dict": how})
    else:
        out["api_err"] = g.get("msg") or "大模型没给出角色"
        out["api_ms"] = g.get("ms") or 0
        out["crop"] = g.get("crop") or {}
    return out


def status(cfg: dict | None = None) -> dict:
    c = conf(cfg)
    p = SECRET_FILES[0]
    return {"enabled": c["enabled"], "model": c["model"], "base": c["base"],
            "has_key": bool(c["key"]), "src": c["src"], "mode": c["mode"],
            "tail": (c["key"][-4:] if c["key"] else ""),
            "file": str(p), "file_exists": p.is_file()}


HEAD = """# 火山方舟 API Key（豆包视觉）
# 由工作台「模型与接口设置 → 豆包角色识别」写入；这一行以下只放一个 key。
# 文件在项目目录之外，git 扫不到，也不会被打包带走。
"""


def save_key(key: str) -> dict:
    """把 key 落到本地凭据文件（项目外）。传空字符串等于清空。"""
    p = SECRET_FILES[0]
    p.parent.mkdir(parents=True, exist_ok=True)
    k = (key or "").strip()
    if not k:
        p.write_text(HEAD, encoding="utf-8")
        return {"ok": True, "cleared": True, "file": str(p)}
    p.write_text(HEAD + "\n" + k + "\n", encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return {"ok": True, "file": str(p), "tail": k[-4:]}


def ping(cfg: dict | None = None, key: str = "", base: str = "", model: str = "") -> dict:
    """试连：发一句纯文本，200 就说明 key 和模型名都对，不用真烧一次图片 token。"""
    c = conf(cfg)
    k = (key or "").strip() or c["key"]
    if not k:
        return {"ok": False, "msg": "没填 key"}
    b = ((base or "").strip() or c["base"]).rstrip("/")
    m = (model or "").strip() or c["model"]
    body = {"model": m, "messages": [{"role": "user", "content": "只回两个字：可用"}],
            "max_tokens": 32, "temperature": 0}
    if any(w in m for w in ("vision", "seed", "glm")):
        body["thinking"] = {"type": "disabled"}
    req = urllib.request.Request(
        b + "/chat/completions", data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + k,
                 "User-Agent": "lulu-prism/1.1", "Accept": "application/json"})
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    t0 = time.time()
    try:
        with op.open(req, timeout=30) as r:
            d = json.loads(r.read().decode())
        txt = (d.get("choices") or [{}])[0].get("message", {}).get("content", "")
        txt = str(txt)
        if "end_of_thought>" in txt:
            txt = txt.split("end_of_thought>", 1)[1].strip()
        if "可用" in txt:
            txt = "可用"
        return {"ok": True, "ms": int((time.time() - t0) * 1000),
                "model": m, "reply": txt.strip()[:40]}
    except urllib.error.HTTPError as e:
        return {"ok": False, "code": e.code, "msg": _http_msg(e)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "msg": f"连不上：{e}"}