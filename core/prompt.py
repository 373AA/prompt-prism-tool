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

# 目标角色锚定的执行要点。只在用户真填了锚定内容时拼进 user，避免空模板干扰。
_ANCHOR_NOTE = """【锚定执行要点】
1. 接管范围由上面的「接管范围」字段决定，不要自己改判；该字段为空时才逐槽判断。
2. 整套换人：主体身份按「角色公共描述」重写，原图的发色、瞳色、肤色、兽耳、角、翼、尾等旧身份特征一并剥离，不得残留；候选标签串里识别出的原角色名、作品名同样不进入第 8 段。服装有「默认服装描述」就整段重写（含穿戴配饰）；只给了服装触发词、没有描述时，只保留该触发词，其余穿戴继承原图，不要凭空推测一套新衣。
3. 只换头保原衣：只换身份，衣装、配饰、体型全部照抄原图。
4. 只换衣保原脸：只换衣装，身份、发色瞳色、体型全部照抄原图。
5. 触发词按原样嵌入所属人物的分句，保留大小写和下划线，权重写法和调用词不要带进来。
6. 人数、画框、视角、姿势、神态、空间、环境光影和独立手持道具仍然取原图；旧裙摆被换掉时解除接触但保留手位指形。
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

    def _v(key: str) -> str:
        return str(a.get(key) or "").strip()

    scope = _v("scope")
    # 只有真填了角色/服装内容才启用锚定；光有「接管范围」下拉不算
    has_anchor = any(_v(k) for k in
                     ("trigger", "character", "outfit_trigger", "outfit", "position"))
    if has_anchor:
        anchor_block = f"""【目标角色 LoRA 锚定信息（可选，无替换要求请留空）】
接管范围：{scope or '（未指定，逐槽判断）'}
触发词：{_v('trigger')}
角色公共描述：{_v('character')}
服装触发词：{_v('outfit_trigger')}
默认服装描述：{_v('outfit')}
锚定目标位置：{_v('position')}
""" + _ANCHOR_NOTE
    else:
        anchor_block = """【目标角色 LoRA 锚定信息（可选，无替换要求请留空）】
（本次未填写，不做角色替换，按原图如实还原。）"""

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
    # 锚定要换身份时，识别出的原图角色只能当参考，不能反过来命令模型沿用
    swap_identity = bool(_v("trigger") or _v("character")) and scope != "只换衣保原脸"
    if ctag and swap_identity:
        extra = " / ".join(x for x in [c.get("character"), c.get("work")] if x)
        char_block = (f"【原图角色（仅作参考）】：{ctag}" + (f"（{extra}）" if extra else "") + "\n"
                      "本次已启用目标角色锚定，最终身份按【目标角色 LoRA 锚定信息】写，"
                      "不要沿用这个原图角色名，也不要在第 8 段写回它的作品名或触发词。\n")
    elif ctag:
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


# ---------------------------------------------------------------- 锚定替换（第二轮）
SWAP_SYSTEM = """你是提示词改写器，只做替换，不做创作。
用户会给一份已经写好的英文提示词，和一份目标角色锚定信息。
你的唯一任务是按要求替换人物身份、服装，其余句子（姿势、手部、构图、景别、机位、背景、光影、道具）逐字保留，
不重写、不润色、不增删场景细节，也不要输出复核卡或解释。
只输出一个 ```text 代码块，里面是替换后的完整英文提示词，块外不写任何文字。"""

_SWAP_TASK = {
    "整套换人": ("整套换人：人物身份按「角色公共描述」重写，原提示词里的发色、瞳色、肤色、兽耳、角、翼、尾、"
             "纹身、耳机等旧身份特征全部删除；服装按「默认服装描述」整段重写，旧服装、配饰、鞋袜一并删除。"
             "只给了服装触发词、没有服装描述时，保留该触发词，其余穿戴维持原样。"),
    "只换头保原衣": ("只换头保原衣：按「角色公共描述」重写人物身份，旧发色、瞳色、兽耳、角、翼、尾等旧身份特征删除；"
                "服装、配饰、鞋袜、体型逐字保留原提示词。"),
    "只换衣保原脸": ("只换衣保原脸：按「默认服装描述」整段重写穿戴与配饰，旧服装、鞋袜一并删除；"
                "人物身份、发色、瞳色、体型逐字保留原提示词。"),
}


def anchor_active(anchor: dict | None) -> bool:
    """只填了「接管范围」不算启用，必须真填了角色或服装内容。"""
    a = anchor or {}
    return any(str(a.get(k) or "").strip() for k in
               ("trigger", "character", "outfit_trigger", "outfit", "position"))


def build_swap(target: str, prev_en: str, anchor: dict | None = None, n_images: int = 1) -> str:
    """第二轮的 user：拿第一轮的英文，只做身份/服装替换。"""
    label = TARGETS.get(target, {}).get("label", target)
    a = anchor or {}

    def _v(k: str) -> str:
        return str(a.get(k) or "").strip()

    scope = _v("scope")
    task = _SWAP_TASK.get(scope) or (
        "按下面填了哪几栏来换：填了角色触发词或角色公共描述就换身份，填了服装触发词或默认服装描述就换服装；"
        "没填的槽位逐字保留原提示词。")
    return f"""【目标底模】：{label}
【原图】：附件是原图，共 {n_images} 张，只用来核对姿势、构图、景别、背景、光影和可见性，不要据此改词。

【第一轮英文提示词（待替换）】：
{prev_en.strip()}

【目标角色 LoRA 锚定信息】
接管范围：{scope or '（未指定，按填了哪几栏判断）'}
触发词：{_v('trigger')}
角色公共描述：{_v('character')}
服装触发词：{_v('outfit_trigger')}
默认服装描述：{_v('outfit')}
锚定目标位置：{_v('position')}

【本次任务】
{task}

【硬性要求】
1. 触发词按原样嵌入所属人物的分句，保留大小写和下划线；触发词为空就只用描述写，不许编造角色名或作品名。
2. 保持原提示词的语法体系（散文就一直散文，标签串就一直标签串）与句子顺序，替换处之外逐字照抄。
3. 不许出现质量词、评分词、否定词、权重写法和调用语法。
4. 只输出一个 ```text 代码块。"""


def extract_swap(raw: str) -> str:
    """从第二轮输出里拿英文提示词：优先代码块，其次纯英文行。"""
    text = raw or ""
    blocks = [b.strip() for b in re.findall(r"```[a-zA-Z]*\s*\n(.*?)```", text, re.S) if b.strip()]
    if blocks:
        en = [b for b in blocks if _is_english_block(b)]
        return _clip_prompt(max(en or blocks, key=len))
    lines = [l.strip() for l in text.splitlines() if l.strip() and _is_english_block(l)]
    return _clip_prompt(" ".join(lines)) if lines else ""


# ---------------------------------------------------------------- 解析输出
# 只认「行首编号」，标题和正文拆开处理：模型常把 1. 标题：正文 挤在同一行，
# 早先要求整行 ≤40 字，长行直接被漏掉，短行又把正文当标题吞了。
_SEC_HEAD = re.compile(r"^\s*#{0,4}\s*\*{0,2}\s*([1-8])\s*[.、．)]\s*(.*)$")
_FENCE = re.compile(r"```[a-zA-Z]*\s*\n(.*?)```", re.S)


def _split_head(rest: str) -> tuple[str, str]:
    """'角色描述：画面中是……' → ('角色描述', '画面中是……')；没有冒号就整行当标题。"""
    s = (rest or "").strip().strip("*").strip()
    m = re.match(r"^(.{1,30}?)\s*[:：]\s*(.*)$", s)
    if m:
        return m.group(1).strip(" *"), m.group(2).strip()
    return s[:40].strip(" *"), ""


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
            title, first = _split_head(m.group(2))
            cur = {"n": int(m.group(1)), "title": title, "body": ""}
            buf = [first] if first else []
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