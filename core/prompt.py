# -*- coding: utf-8 -*-
"""按出图底模拼 system，按模式拼 user，再把模型输出拆回结构。"""
from __future__ import annotations

import re
from pathlib import Path

TARGETS = {
    "anima":       {"label": "Anima",          "ref": "references/anima-reverse.md",           "kind": "tag"},
    "illustrious": {"label": "IllustriousXL",  "ref": "references/illustrious-xl-reverse.md",  "kind": "tag"},
    "krea2":       {"label": "Krea2",          "ref": "references/krea2-moss-reverse.md",      "kind": "prose"},
    "moss":        {"label": "Moss",           "ref": "references/krea2-moss-reverse.md",      "kind": "prose"},
}

_TAIL = """

---

## 本次执行提醒（覆盖前文任何冲突）

1. 直接从【参数与四轮强取证复核卡】开始，不要写"好的""收到""我明白了"这类开场。
2. 卡片之后依次给 1–7 段中文，每段一行标题加正文。
3. 最后给第 8 段：一个 ```text 代码块，里面只放最终英文提示词，块外不要解释。
4. 只写图里能看见的东西。看不清、被遮、出框的一律不写，不要补。
5. 质量词、评分、分辨率、权重、画师名、否定词都不许进第 8 段。
"""


def build_system(skill_dir: str, target: str) -> str:
    root = Path(skill_dir)
    if not root.is_dir():
        raise RuntimeError(f"skill 目录不存在：{skill_dir}")
    if target not in TARGETS:
        raise RuntimeError(f"未知底模：{target}")

    parts = []
    for rel in ("SKILL.md", "references/multi-round-audit.md", TARGETS[target]["ref"]):
        p = root / rel
        if not p.exists():
            raise RuntimeError(f"缺文件：{p}")
        parts.append(p.read_text("utf-8"))
    parts.append(f"\n\n【本次目标底模】：{TARGETS[target]['label']}\n")
    return "\n\n---\n\n".join(parts) + _TAIL


def build_user(mode: str, target: str, meta: str = "", prev_en: str = "",
               anchor: dict | None = None, n_images: int = 1,
               meta_src: str = "raw", consensus_only: bool = False,
               char: dict | None = None) -> str:
    label = TARGETS.get(target, {}).get("label", target)
    a = anchor or {}
    anchor_block = f"""【目标角色 LoRA 锚定信息（可选，无替换要求请留空）】
触发词：{a.get('trigger', '')}
角色公共描述：{a.get('character', '')}
服装触发词：{a.get('outfit_trigger', '')}
默认服装：{a.get('outfit', '')}
锚定目标位置：{a.get('position', '')}"""

    if mode == "mode3":
        return f"""【目标底模】：{label}
【图 1 原图／图 2 成品】：按此顺序标注，附件已按此顺序给出，共 {n_images} 张。
【上一轮完整英文提示词】：
{prev_en.strip() or '（空）'}

{anchor_block}

走 Mode 3。请按 Diff 输出契约给一张顶部卡、差异诊断、增量变更清单和完整的英文第 8 段。"""

    meta_txt = meta.strip()
    from_tagger = meta_src == "tagger" and bool(meta_txt)

    if from_tagger and consensus_only:
        meta_head = (
            "【前置反推模型给出的候选 booru 标签（不是原始元数据）】：\n"
            "下面这些是两个判别式 tagger（WD14 / Booru 系）都认下的标签，只当召回参考：\n"
            "1) 置信较高，但仍要回图确认位置与归属，画面里没有的照样删；\n"
            "2) 复数/近义重复项要合并或剔除，不要照抄成堆；\n"
            "3) blurry、lowres、worst quality、cover image 这类质量/截图痕迹标签一律不采纳；\n"
            "4) 只有一个模型认出的长尾标签已被剔除，若你在图上看到清单外的明显细节，直接按图像补写，"
            "不要因为清单里没有就不写。\n"
        )
    elif from_tagger:
        meta_head = (
            "【前置反推模型给出的候选 booru 标签（不是原始元数据）】：\n"
            "下面这串标签按来源分了档，来自判别式 tagger（WD14 / Booru 系），只当召回参考：\n"
            "1) 标「N 个模型都认」的是高置信，仍要回图确认位置与归属；\n"
            "2) 标「只有 X 认」的是单模型判断，必须逐条在图里找到证据，找不到就删；\n"
            "3) 给错的、复数/近义重复项要合并或剔除，不要照抄成堆；\n"
            "4) blurry、lowres、worst quality、cover image 这类质量/截图痕迹标签一律不采纳。\n"
        )
    else:
        meta_head = "【原始提示词／生成元数据（可空）】："

    which = ("Mode 1（原图＋原词／元数据）"
             if (mode == "mode1" and meta_txt and not from_tagger) else "Mode 2（仅原图）")

    c = char or {}
    ctag = str(c.get("tag") or "").strip()
    if ctag:
        extra = " / ".join(x for x in [c.get("character"), c.get("work")] if x)
        char_block = (f"【角色（已识别）】：{ctag}" + (f"（{extra}）" if extra else "") + "\n"
                      "角色标签已经放在标签串最前面。第 8 段请沿用这个角色名，不要换成别的角色或写回 "
                      "original / oc；如果画面明显不是这个角色，按图改，并在第 1 段说明判断依据。\n")
    else:
        char_block = ("【角色】：未识别（空）\n"
                      "本地反推和豆包都没给出角色名。不要编造作品名或角色名，第 8 段不要出现任何角色/"
                      "作品标签，按画面特征描述即可。\n")

    return f"""【目标底模】：{label}
{char_block}
{meta_head}
{meta_txt or '（空）'}

{anchor_block}

附件为原图，共 {n_images} 张。请走 {which}，先出卡再给 1–7 段中文和第 8 段英文。"""


def build_messages(system: str, user_text: str, images: list[str]) -> list[dict]:
    """images 是 data:image/...;base64,xxx 字符串列表。"""
    content: list[dict] = [{"type": "text", "text": user_text}]
    for img in images:
        if img:
            content.append({"type": "image_url", "image_url": {"url": img}})
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": content},
    ]


# ---------------------------------------------------------------- 解析输出
_SEC_HEAD = re.compile(
    r"^\s*#{0,4}\s*\*{0,2}\s*([1-8])\s*[.、．)]\s*(.{0,40}?)\s*\*{0,2}\s*$")
_FENCE = re.compile(r"```[a-zA-Z]*\s*\n(.*?)```", re.S)


def _clip_prompt(s: str) -> str:
    s = s.strip()
    s = re.sub(r"^\s*(?:```[a-zA-Z]*|```)", "", s).strip("`").strip()
    s = re.sub(r"\s*\n\s*", " ", s)
    return s.strip(" ,")


def _is_english_block(s: str) -> bool:
    """提示词块基本是纯英文；复核卡那种块里中文占大头，用来排除。"""
    cn = len(re.findall(r"[\u4e00-\u9fff]", s))
    return cn / max(1, len(s)) < 0.12


def extract(raw: str) -> dict:
    """把模型输出拆成 prompt / sections / card。"""
    text = raw or ""
    sections: list[dict] = []
    buf: list[str] = []
    cur: dict | None = None
    for line in text.splitlines():
        m = _SEC_HEAD.match(line.strip())
        if m and (m.group(1).isdigit()):
            if cur:
                cur["body"] = "\n".join(buf).strip()
                sections.append(cur)
            cur = {"n": int(m.group(1)), "title": m.group(2).strip(" :：*"), "body": ""}
            buf = []
        elif cur:
            buf.append(line)
    if cur:
        cur["body"] = "\n".join(buf).strip()
        sections.append(cur)

    prompt = ""
    # 优先找第 8 段里的代码块（标题可能带 ** 或 ###）
    m8 = re.search(r"(?m)^\s*#{0,4}\s*\*{0,2}\s*8\s*[.、．)]", text)
    tail = text[m8.start():] if m8 else text

    def _pick(blocks: list[str]) -> str:
        eng = [b for b in blocks if _is_english_block(b)]
        pool = eng or blocks
        return _clip_prompt(max(pool, key=len)) if pool else ""

    prompt = _pick(_FENCE.findall(tail))
    if not prompt and m8:
        prompt = _pick(_FENCE.findall(text))

    # 第 8 段正文兜底
    if not prompt:
        for s in sections:
            if s["n"] == 8:
                body = _pick(_FENCE.findall(s["body"])) or _clip_prompt(s["body"])
                prompt = body
                break

    # 全文再兜一次：取最长的英文代码块
    if not prompt:
        eng = [b for b in _FENCE.findall(text) if _is_english_block(b)]
        if eng:
            prompt = _clip_prompt(max(eng, key=len))

    card = ""
    if sections and sections[0]["n"] == 1:
        # 第一个 1 段之前的都算卡
        head = text.split(sections[0]["body"])[0] if sections[0]["body"] else ""
        idx = text.find(sections[0]["body"]) if sections[0]["body"] else -1
        card = text[:idx].strip() if idx > 0 else ""
    else:
        m1 = re.search(r"(?m)^\s*#{0,4}\s*\*{0,2}\s*1\s*[.、．)]", text)
        card = text[:m1.start()].strip() if m1 else ""

    chinese = [s for s in sections if 1 <= s["n"] <= 7]
    # 模型常把第 8 段的代码块直接接在第 7 段后面，正文里要截掉
    for s in chinese:
        if "```" in s["body"]:
            s["body"] = s["body"].split("```")[0].strip()
    return {"prompt": prompt, "sections": chinese, "card": card, "raw": text}