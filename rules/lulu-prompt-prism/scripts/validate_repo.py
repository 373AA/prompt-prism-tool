#!/usr/bin/env python3
"""Read-only validation of the source contracts, examples, and distributable prompts."""

import argparse
import codecs
import csv
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# Running this command without -B must still be read-only.
sys.dont_write_bytecode = True
from build_dist import ROOT, configure_cli_output, render_all
from source_metadata import FORBIDDEN, run_metadata_regressions
from validation_cases import declared_input, run_cases, split_declared

MODELS = {
    "il": ("illustrious-xl-reverse.md", "to_illustrious_xl.md"),
    "anima": ("anima-reverse.md", "to_anima.md"),
    "km": ("krea2-moss-reverse.md", "to_krea2_moss.md"),
}
DIFF = "mode3_diff_repair.md"
# Only required regression examples are enumerated. Additional annotated examples are linted too.
REQUIRED = {model: {model + suffix for suffix in ("-a", "-b", "-anchor")} for model in MODELS}
REQUIRED["km"].add("km-c")
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})(.*)$")
MARKER = re.compile(r"^\s*<!--\s*example\s+(.+?)\s*-->\s*$")
INLINE = re.compile(r"\x60([^\x60]+)\x60")
CAMERA = {"upper body", "close-up", "portrait", "cowboy shot", "full body", "wide shot",
          "from above", "from below", "straight-on", "eye level", "from side", "from behind", "dutch angle"}
ANIMA_CAMERA = CAMERA | {"medium shot", "high angle", "low angle", "high-angle view", "low-angle view",
                         "high angle view", "low angle view", "eye-level view", "frontal view"}
FEET_OUT_OF_FRAME = re.compile(r"\bfeet\s+(?:are\s+)?out\s+of\s+(?:the\s+)?frame\b", re.I)
UPPER_BODY_FRAMING = re.compile(
    r"(?:^|[,.;])\s*upper[- ]body(?=\s*(?:[,.;]|$))|\bupper[- ]body[- ](?:shot|view|crop|portrait|framing)\b"
    r"|\b(?:cropped|framed) (?:to|at) (?:the |her |his |their )?upper[- ]body\b", re.I)
MULTIPLE_FRAMINGS = re.compile(
    r"\b(?:diptych|triptych|storyboard|collage|inset|(?:split|multi)[-_ ](?:screen|views?|panels?)|"
    r"(?:two|multiple|separate|different)[-_ ](?:views?|panels?|shots?|frames?)|"
    r"(?:first|second|left|right|top|bottom)[-_ ]panel)\b", re.I)
WINDOW_SILL_CONTACT = re.compile(
    r"\b(?:lean(?:s|ing|ed)?(?: forward| back)?|sitting|seated|kneeling|"
    r"(?:chin|head|forearms?|arms?|elbows?|hands?|palms?)"
    r"(?:\s+(?:rest(?:s|ing|ed)?|lie|lies|flat|is|are|placed|crossed|folded|stacked)){0,3})"
    r"\s+on\s+(?:(?:the|a)\s+)?window\s+sill\b", re.I)
ACTIONS = {"sitting", "standing", "kneeling", "holding hands", "crossed legs", "looking at another",
           "looking at viewer", "looking at each other", "hand on own thigh", "light smile", "waving"}
BACKGROUND = {"indoors", "outdoors", "bedroom", "classroom", "window", "street", "sunlight",
              "backlighting", "simple background", "white background", "monochrome background"}
MEDIUM = re.compile(r"^(?:an? (?:anime-style |digital )?illustration|a photograph|a 3d render)\b", re.I)
KM_FRAMING = re.compile(r"\b(?:close[- ]up|portrait|cowboy shot|(?:full|upper)[- ]body|medium[- ]length|"
                        r"(?:chest|waist|knees?)[- ]up|(?:wide|medium|long|full|tight) (?:shot|view)|framed|crop(?:ped)?)\b", re.I)
# Match a position in the picture. Handedness and camera directions have their own slots.
FRAME_POSITION = re.compile(
    r"\b(?:(?:on|at|to|in|near) (?:the |frame )?(?P<place>left|right|cent(?:er|re)|middle|foreground|background)"
    r"|(?P<centered>cent(?:ered|red))|(?:frame|viewer(?:'s)?)[- ](?P<side>left|right))\b", re.I)
BODY_AFTER_POSITION = re.compile(
    r"(?:(?:[- ]hand)?(?: side| half| edge)? of (?:her |his |their |its |the (?:woman's |man's )?)|[- ])"
    r"(?:hand(?![- ]side)|arm|leg|foot|eye|sleeve|wrist|shoulder|hip|face|head|body|chest|cheek|collar)\b", re.I)
KM_ANGLE = re.compile(r"\b(?:eye[- ]level|(?:slightly )?(?:elevated|low|high|overhead|frontal|side|rear|oblique)[- ](?:angle|view|shot)|(?:from|viewed|seen|camera) (?:slightly )?(?:above|below|behind|overhead)|from the (?:left|right|front|side|rear)|straight[- ]on)\b", re.I)
KM_PREDICATE = re.compile(r"\b(?:shows?|depicts?|features?|presents?|captures?|frames?|portrays?|places?|centers?|includes?|is|are)\b", re.I)
RAW_MODE = "目标LoRA原词直出"
LOCK_MODE = "原样锁定全词块"
SYMBOL = re.compile(r"^[a-z0-9^;:<>~.°-]?_[a-z0-9^;:<>~.°-]?$")
CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
TAG_MEDIUM = re.compile(r"\b(?:anime[ _-]style|(?:anime|digital)[ _-]illustration|pixel[ _-]art|3d[ _-]render)\b"
                        r"|(?:^|[.,;] )3d(?=\s*(?:[.,;]|$))", re.I)
UNESCAPED_GROUP = re.compile(r"(?<!\\)(?:\\\\)*[()\[\]{}]")


def read_text(path):
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise ValueError(f"{path.name}: 需要 UTF-8 无 BOM、LF")
    return raw.decode("utf-8")


def check_text_encoding(path):
    """Validate large repository CSVs without retaining their contents."""
    decoder = codecs.getincrementaldecoder("utf-8")()
    first = True
    with path.open("rb") as stream:
        while chunk := stream.read(65536):
            if (first and chunk.startswith(b"\xef\xbb\xbf")) or b"\r" in chunk:
                raise ValueError(f"{path.name}: 需要 UTF-8 无 BOM、LF")
            decoder.decode(chunk)
            first = False
        decoder.decode(b"", final=True)


@dataclass(frozen=True)
class Example:
    id: str
    target: str
    triggers: tuple
    payload: str
    line: int
    switches: tuple = ()
    training: tuple = ()


def markdown(text, require_examples=False):
    """Return examples, positively annotated IL tokens and structural diagnostics with source lines."""
    lines = text.splitlines()
    examples, positives, errors = [], [], []
    ticks, opened, metadata = "", 0, None
    payload = []
    pending, need_inline = None, False
    for n, line in enumerate(lines, 1):
        marker = MARKER.fullmatch(line)
        if ticks:
            if re.fullmatch(r" {0,3}" + re.escape(ticks[0]) + "{" + str(len(ticks)) + r",}[ \t]*", line):
                if metadata is not None:
                    examples.append(Example(metadata["id"], metadata["target"], tuple(metadata["triggers"]),
                                            "\n".join(payload), opened + 1, tuple(metadata.get("switches", [])),
                                            tuple(metadata.get("training", []))))
                ticks, metadata = "", None
            else:
                if marker:
                    errors.append((n, "M01 示例标记被前一个代码围栏吞入"))
                payload.append(line)
            continue

        if need_inline:
            spans = INLINE.findall(line)
            if not spans:
                errors.append((n, "M02 il-positive 后缺少同一行的正例代码"))
            positives.extend((n, span) for span in spans)
            need_inline = False
        fence = FENCE.match(line)
        if fence and not (fence[1][0] == chr(96) and chr(96) in fence[2]):
            ticks, opened, payload = fence[1], n, []
            info = fence[2].strip().split()
            if pending:
                if info != ["text"]:
                    errors.append((n, "M03 示例须使用 text 围栏"))
                metadata, pending = pending, None
            elif require_examples and info and info[0].casefold() == "text":
                errors.append((n, "E06 目标规范的正例代码块应逐一标记归属"))
            continue
        if pending:
            errors.append((n, "M04 示例标记须紧邻代码围栏"))
            pending = None
        if marker:
            try:
                obj = json.loads(marker[1])
                if (not isinstance(obj, dict) or not isinstance(obj.get("id"), str) or not obj["id"] or
                        obj.get("target") not in MODELS or not isinstance(obj.get("triggers"), list) or
                        any(not isinstance(s, str) or not s.strip() or s.strip() != s or "," in s
                            for s in obj["triggers"])):
                    raise ValueError("需 id、target、triggers 列表")
                for key in ("switches", "training"):
                    if key in obj and (not isinstance(obj[key], list) or
                                       any(not isinstance(v, str) or not v for v in obj[key])):
                        raise ValueError(f"{key} 需要非空字符串列表")
                pending = obj
            except (TypeError, ValueError) as err:
                errors.append((n, f"M05 无效的示例标记 {err}"))
        elif line.strip() == "<!-- il-positive -->":
            need_inline = True
        elif re.match(r"^\s*<!--\s*example\b", line):
            errors.append((n, "M05 示例标记格式无效"))
    if ticks:
        errors.append((opened, "M06 围栏未闭合"))
    if pending or need_inline:
        errors.append((len(lines), "M07 文件末尾的示例标记没有内容"))
    return examples, positives, errors


def normalized_switch(text):
    return re.sub(r"\s+", "", text)


def requested_names(docs):
    """Keep only names used by this repository when validating a full external snapshot."""
    wanted = set()
    for body in docs.values():
        found, positive, _ = markdown(body)
        strings = [ex.payload for ex in found] + [span for _, span in positive]
        strings.extend(s for ex in found for s in (*ex.triggers, *ex.training))
        strings.extend(re.findall(r"(?m)^(?:默认服装|角色公共描述|服装触发词|触发词)[：:]([^\n]+)", body))
        for candidate in strings:
            for part in re.split(r"[,，]|\.\s+", candidate):
                name = part.strip().replace(" ", "_").replace(r"\(", "(").replace(r"\)", ")")
                wanted.add(name)
                wanted.add(name.casefold())
    return wanted


def load_catalog(tags_path, aliases_path, wanted=None, *, check_all_aliases=False):
    """Bundled data uses canonical LF. An external raw API CSV may use BOM/CRLF."""
    def rows(path, required):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not required.issubset(reader.fieldnames or ()):
                raise ValueError(f"{path}: 词表缺少列 {sorted(required - set(reader.fieldnames or ()))}")
            for row in reader:
                if any(row[k] is None for k in required):
                    raise ValueError(f"{path}:{reader.line_num} 数据列不完整")
                yield reader.line_num, row

    tags, aliases = {}, {}
    for number, row in rows(aliases_path, {"antecedent_name", "consequent_name", "status"}):
        if row["status"] != "active":
            continue
        name = row["antecedent_name"]
        if wanted is not None and name not in wanted and not check_all_aliases:
            continue
        if name in aliases and aliases[name] != row["consequent_name"]:
            raise ValueError(f"{aliases_path}:{number} 活动别名冲突 {name}")
        aliases[name] = row["consequent_name"]
    if wanted is not None:
        wanted = wanted.union(aliases.values())
    for number, row in rows(tags_path, {"name", "category", "is_deprecated", "post_count"}):
        name = row["name"]
        if wanted is not None and name not in wanted:
            continue
        deprecated = row["is_deprecated"].lower()
        if not name or name in tags or deprecated not in {"true", "false", "0", "1"}:
            raise ValueError(f"{tags_path}:{number} 词表名称重复/缺失或弃用标志无效 {name!r}")
        try:
            tags[name] = (int(row["category"]), deprecated in {"true", "1"}, int(row["post_count"]))
        except ValueError as err:
            raise ValueError(f"{tags_path}:{number} category/post_count 非整数 {name!r}") from err
    if not tags:
        raise ValueError("词表为空")
    for name, target in aliases.items():
        issues = catalog_issues(target, tags, aliases)
        label = target.replace("_", " ")
        issues.extend(rule for rule, pattern in FORBIDDEN.items() if re.search(pattern, label, re.I))
        if TAG_MEDIUM.search(label):
            issues.append("S03 IL 媒介词")
        if issues:
            raise ValueError(f"{aliases_path}: 活动别名 {name} 的目标 {target} 不可准入 ({', '.join(issues)})")
    return tags, aliases


def catalog_issues(key, tags, aliases):
    errors = []
    if key in aliases:
        errors.append(f"IL04 别名 {key!r} 应审核规范词 {aliases[key]!r}")
    if key not in tags:
        return errors + [f"IL05 未证实词 {key!r}"]
    cat, deprecated, count = tags[key]
    if cat != 0 or deprecated or count <= 0:
        errors.append(f"IL06 不可准入 {key!r} (category={cat}, deprecated={deprecated}, count={count})")
    return errors


def il_tags(payload, triggers, tags, aliases, raw_training=()):
    errors = []
    if TAG_MEDIUM.search(payload) or MEDIUM.match(payload):
        errors.append("S03 常规标签图混入媒介")
    if not payload or payload != payload.strip() or "\n" in payload or re.search(r",(?! [^\s])| ,|\s{2,}|[，。]", payload):
        errors.append("IL01 需要单行、英文逗号和一个空格")
    for token in payload.split(", "):
        if token in triggers:
            continue
        literal = token.replace(r"\(", "(").replace(r"\)", ")")
        canonical = literal.replace(" ", "_")
        trained_spelling = literal == canonical and (literal in raw_training or token in raw_training)
        if (token != token.lower() or not token.isascii() or
                ("_" in token and not SYMBOL.fullmatch(token) and not trained_spelling)):
            errors.append(f"IL02 大小写/下划线/非英文错误 {token!r}")
        if re.search(r"(?<!\\)[()]|\\\\|\\(?![()])", token):
            errors.append(f"IL03 字面括号必须且只能单次转义 {token!r}")
        errors.extend(catalog_issues(canonical, tags, aliases))
    return errors


def frame_places(text):
    places = set()
    for match in FRAME_POSITION.finditer(text):
        if BODY_AFTER_POSITION.match(text, match.end()):
            continue
        place = (match["place"] or match["side"] or "center").lower()
        places.add({"centre": "center", "middle": "center"}.get(place, place))
    return places


def requested_places(position):
    labels = {"left": r"(?:观者|画面|图中|靠|偏)左|左侧|左边|左方|^左$|\bleft\b",
              "right": r"(?:观者|画面|图中|靠|偏)右|右侧|右边|右方|^右$|\bright\b",
              "center": r"居中|中间|中央|中部|正中|^中$|\b(?:cent(?:er|re)|middle)\b",
              "foreground": r"前景|前排|前方|^前$|\bforeground\b",
              "background": r"背景|后景|后排|后方|^后$|\bbackground\b"}
    return {key for key, pattern in labels.items() if re.search(pattern, position, re.I)}


def delimited_spans(text, delimiter, start, end):
    for match in delimiter.finditer(text, start, end):
        yield start, match.start()
        start = match.end()
    yield start, end


def binding_issues(ex, matches, fields):
    """Check the sentence containing a trigger against the selected subject and its clothing."""
    target_places = requested_places(fields.get("锚定目标位置", ""))
    role_words = set(split_declared(fields.get("触发词", "")))
    outfit_words = set(ex.triggers) - role_words if fields else set()
    # Mask whole identifiers before locating frame positions, "and" or outfit vocabulary.
    # A literal training name may contain any of those words. Keep all original offsets.
    shadow = list(ex.payload)
    for match in matches:
        shadow[match.start():match.end()] = " " * len(match[0])
    text = "".join(shadow)
    count_tags = re.findall(r"\b(\d+)(?:girls?|boys?)\b", text)
    horizontal_places = frame_places(text) & {"left", "center", "right"}
    multiple = (sum(map(int, count_tags)) > 1 or
                bool(re.search(r"\b(?:two|three|four|several) (?:people|figures|women|men|girls|boys)\b",
                               text, re.I)) or
                (not count_tags and len(horizontal_places) > 1))
    # A solo Anima tag list has one owner and no natural-language clauses.
    if not multiple and ex.target == "anima" and not re.search(r"[.!?;]\s", text):
        tags = ex.payload.split(", ")
        first = next((i for i, tag in enumerate(tags) if not re.fullmatch(r"\d+(?:girls?|boys?)|solo", tag)), len(tags))
        role_order = tuple(t for t in ex.triggers if t in role_words)
        if tuple(tags[first:first + len(role_order)]) != role_order:
            return ["A07 单人角色触发词应紧接人数与独处标签"]
        return []
    errors = []
    observed_owner = set()
    last_owner = set()
    sentences = re.compile(r"[.!?;](?=\s|$)|\b(?:whereas|while)\b", re.I)
    cast_join = re.compile(r"\band\b|,\s+(?=(?:a|an|the)\s)", re.I)
    for start, end in delimited_spans(text, sentences, 0, len(text)):
        # A coordinated cast introduction often places two subjects in a single sentence.
        # Split only between explicitly positioned subjects, keeping hair/outfit lists together.
        bounds = [start]
        for a, b in delimited_spans(text, cast_join, start, end):
            if frame_places(text[bounds[-1]:a]) and frame_places(text[a:b]):
                bounds.append(a)
        bounds.append(end)
        for a, b in zip(bounds, bounds[1:]):
            clause = text[a:b]
            if not clause.strip() and not any(a <= m.start() < b for m in matches):
                continue
            places = frame_places(clause)
            if not places and re.match(r"^\s*(?:she|he|her|his|their|they)\b", clause, re.I):
                places = last_owner
            for match in matches:
                if not a <= match.start() < b:
                    continue
                token = match[0]
                if (multiple and not places) or (places and target_places and not target_places <= places):
                    errors.append(f"A06 触发词缺少所属目标人物的定位 {token!r}")
                observed_owner.update(places)
                before, after = text[a:match.start()], text[match.end():b]
                wear_before = re.search(r"\b(?:wears?|wearing|dressed in|clad in|donning)\b", before, re.I)
                wear_after = re.match(r"\s+(?:outfit|costume|uniform|attire|dress|coat|bodysuit|jacket)\b", after, re.I)
                if token in outfit_words and not (wear_before or wear_after):
                    errors.append(f"A07 服装触发词缺少衣装分句 {token!r}")
                if token in role_words and (wear_after or re.search(
                        r"\b(?:wears?|wearing|dressed in|clad in)\s+(?:(?:the|a|an)\s+)?$", before, re.I)):
                    errors.append(f"A07 角色触发词误入服装槽 {token!r}")
            last_owner = places
        if len(bounds) > 2:
            last_owner = set()  # The previous sentence introduced several possible antecedents.
    if multiple and ({"left", "right"} <= observed_owner or {"foreground", "background"} <= observed_owner or
                     ("center" in observed_owner and observed_owner & {"left", "right"})):
        errors.append("A06 同一目标的触发词被分配给不同人物")
    return errors


def conflicting_single_crop(text):
    if not re.search(r"\bcowboy[- ]shot\b", text, re.I) or not UPPER_BODY_FRAMING.search(text):
        return False
    if MULTIPLE_FRAMINGS.search(text):
        return False
    if re.search(r"\b(?:another|the other) (?:on|at|to|in|near|beside)\b", text, re.I):
        return False
    counts = re.findall(r"\b(\d+)(?:girls?|boys?|others?)\b", text, re.I)
    if counts and sum(map(int, counts)) != 1:
        return False
    # Later sentences can introduce another person, or simply refer back to the same one.
    cast = re.findall(r"\b(?:(the same|the) )?(wom[ae]n|m[ae]n|girls?|boys?|child(?:ren)?|persons?|people|figures?)\b",
                      text.lower())
    if not cast:
        if counts or re.search(r"(?:^|,)\s*solo\s*(?:,|$)", text, re.I):
            return True
        # A named character may be described entirely with pronouns instead of a count or cast noun.
        pronouns = set(re.findall(r"\b(?:she|her|he|him|his|they|them|their)\b", text.lower()))
        return bool(pronouns) and (pronouns <= {"she", "her"} or pronouns <= {"he", "him", "his"})
    subject = cast[0][1]
    return (subject in {"woman", "man", "girl", "boy", "child", "person", "figure"}
            and all(article and noun == subject for article, noun in cast[1:])
            and (len(cast) == 1 or not {"left", "right"} <= frame_places(text)))


def validate_example(ex, tags, aliases, fields=None):
    p = ex.payload
    errors = [code for code, pattern in FORBIDDEN.items() if re.search(pattern, p, re.I)]
    if (not p or p != p.strip() or CJK.search(p) or "\n" in p or
            any(ch.isalpha() and not ch.isascii() for ch in p)):
        errors.append("E01 最终提示词必须为独立单行英文")
    if len(set(ex.triggers)) != len(ex.triggers):
        errors.append("A01 重复白名单标识")
    spans = []
    visual_text = p
    if ex.triggers:
        if ex.target == "il":
            items = p.split(", ")
            actual = tuple(t for t in items if t in ex.triggers)
            visual_text = ", ".join(t for t in items if t not in ex.triggers)
        else:
            names = "|".join(re.escape(t) for t in sorted(ex.triggers, key=len, reverse=True))
            pattern = re.compile(r"(?<![\w-])(?:" + names + r")(?![\w-])")
            matches = list(pattern.finditer(p))
            actual = tuple(match[0] for match in matches)
            spans = [match.span() for match in matches]
            visual_text = pattern.sub(" ", p)
            errors.extend(binding_issues(ex, matches, fields or {}))
        if actual != ex.triggers:
            errors.append("A02 显式目标标识须逐项按声明顺序各出现一次")
    for identifier in ex.triggers:
        row = tags.get(identifier.casefold().replace(" ", "_").replace(r"\(", "(").replace(r"\)", ")"))
        if row and row[0] == 1:
            errors.append(f"S02 目标栏内的画师词 {identifier!r}")
    raw_training = set()
    switches = {normalized_switch(s) for s in ex.switches}
    if switches - {RAW_MODE, LOCK_MODE}:
        errors.append("A04 未知锚定开关")
    if RAW_MODE in switches and ex.target == "il" and ex.training:
        raw_training = set(ex.training)
    if ex.target == "il":
        errors.extend(il_tags(p, set(ex.triggers), tags, aliases, raw_training))
    if ex.target == "anima":
        for token in p.split(", "):
            row = tags.get(token.replace(" ", "_"))
            if row and row[0] == 1:
                errors.append(f"S02 画师标签 {token!r}")
    if UNESCAPED_GROUP.search(p):
        errors.append("I02 残留强调包装")
    # IL can retain the approved library spelling of a training tag; scope and catalog checks above still apply.
    geometry = visual_text.replace("_", " ") if ex.target == "il" else visual_text
    if FEET_OUT_OF_FRAME.search(geometry):
        errors.append("E08 足部出框时应省略足部描述")
    if conflicting_single_crop(geometry):
        errors.append("O02 单人单取景的 upper body 和 cowboy shot 互斥")
    if ex.target in {"il", "anima"}:
        tokens = p.split(". ", 1)[0].rstrip(".").split(", ")
        camera_terms = ANIMA_CAMERA if ex.target == "anima" else CAMERA
        order_tokens = visual_text.split(". ", 1)[0].rstrip(".").split(", ") if ex.target == "anima" else tokens
        cameras = [i for i, t in enumerate(order_tokens) if t in camera_terms]
        for group, label in ((ACTIONS, "动作"), (BACKGROUND, "背景")):
            positions = [i for i, t in enumerate(order_tokens) if t in group]
            if positions and cameras and ((group is ACTIONS and max(positions) > min(cameras)) or
                                         (group is BACKGROUND and min(positions) < max(cameras))):
                errors.append("O01 景别须在动作之后、背景之前 (" + label + ")")
        if ex.target == "anima" and (TAG_MEDIUM.search(p) or MEDIUM.match(p)):
            errors.append("S03 常规标签图混入媒介")
        if "solo" in tokens and ({"1boy", "1girl"} <= set(tokens) or
                                any(re.fullmatch(r"[2-9]\d*(?:girls|boys)", t) for t in tokens)):
            errors.append("E02 独处与多人计数冲突")
        if "solo" in tokens and len(set(tokens)) != len(tokens):
            errors.append("E03 完全相同的标签重复")
        if ex.target == "anima":
            # Compare unambiguous slot words throughout binding sentences as well as the tag prefix.
            def offsets(group, text=visual_text):
                pattern = r"(?<![a-z])(?:" + "|".join(re.escape(t) for t in group) + r")(?![a-z])"
                return [match.start() for match in re.finditer(pattern, text, re.I)]
            camera = offsets(ANIMA_CAMERA - {"upper body"})
            camera.extend(match.start() for match in UPPER_BODY_FRAMING.finditer(visual_text))
            action = offsets(ACTIONS | {"holds", "hold", "grips", "holding", "grasps", "smiles"})
            # A window sill supporting the subject belongs in the action clause. Preserve offsets.
            scene_text = WINDOW_SILL_CONTACT.sub(lambda m: " " * len(m[0]), visual_text)
            environment = offsets(BACKGROUND, scene_text)
            if camera and ((action and max(action) > min(camera)) or (environment and min(environment) < max(camera))):
                errors.append("O01 关系句和标签中的动作、景别、背景顺序不符")
            if "holding hands" in tokens and re.search(r"\b(?:holds?|holding|grasps?)\b[^.]{0,64}\bhand\b", p.split(". ", 1)[-1], re.I):
                errors.append("E07 全局标签和绑定句重复同一牵手动作")
    if ex.target == "km":
        first = p.split(".", 1)[0]
        verb = KM_PREDICATE.search(first)
        if not (MEDIUM.match(first) and verb and KM_FRAMING.search(first, 0, verb.start())
                and KM_ANGLE.search(first, 0, verb.start()) and frame_places(first[verb.end():])):
            errors.append("K01 首句依次需要中性媒介、景别/机位、谓语、主体位置")
        if not p.endswith("."):
            errors.append("K02 需要完整自然英文段落")
    # Underscored identity strings are confined to the user's declared target identifiers.
    if ex.target != "il":
        for raw in re.finditer(r"(?<!\w)[A-Za-z0-9_]+_[A-Za-z0-9_]+(?!\w)", p):
            if not SYMBOL.fullmatch(raw[0]) and not any(a <= raw.start() and raw.end() <= b for a, b in spans):
                errors.append(f"A03 未声明的下划线标识 {raw[0]!r}")
    return errors


def inspect_product(name, text):
    issues = []
    if len(re.findall(r"^# ", text, re.M)) != 1:
        issues.append("D01 单文件应有唯一一级标题")
    if re.search(r"references[/\\]|\bSKILL\.md\b|scripts[/\\]|<!--\s*/?part\b", text, re.I):
        issues.append("D02 发布版残留仓库路径/构建标记")
    model_terms = {"il": r"\bIllustrious(?:XL)?\b", "anima": r"\bAnima\b", "km": r"\b(?:Krea\s*2|Moss)\b"}
    for model, (_, product) in MODELS.items():
        if product == name:
            for other, pattern in model_terms.items():
                if other != model and re.search(pattern, text, re.I):
                    issues.append(f"D03 混入其他底模规则 {other}")
    if not all(t in text for t in ("【参数与四轮强取证复核卡】", "R1", "R2", "R3", "R4", "三准三禁", "待复核")):
        issues.append("D04 缺少全模式四轮复核卡/修订锁/待复核")
    cards = re.findall(r"(?m)^【参数与四轮强取证复核卡】[ \t]*\n((?:^-[^\n]*\n?)+)", text)
    if len(cards) != 1 or re.findall(r"(?m)^- (R[1-4]|待复核)", cards[0]) != ["R1", "R2", "R3", "R4", "待复核"]:
        issues.append("D08 复核卡须包含有序 R1–R4 及独立待复核栏")
    return issues


def repository_texts(root):
    for base, subdirs, files in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if d != "__pycache__" and (not d.startswith(".") or d == ".github"))
        for filename in sorted(files):
            path = Path(base, filename)
            if path.suffix in {".md", ".py", ".csv", ".yml", ".yaml"} or filename in {".gitattributes", "LICENSE"}:
                yield path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tags", type=Path, help="可选全量 Danbooru CSV")
    parser.add_argument("--aliases", type=Path, help="可选 Danbooru 别名 CSV")
    args = parser.parse_args(argv)
    bundled_tags = ROOT / "data/il_tags.csv"
    bundled_aliases = ROOT / "data/il_aliases.csv"
    external_inputs = {path.resolve() for path in (args.tags, args.aliases) if path}
    external_inputs -= {bundled_tags.resolve(), bundled_aliases.resolve()}
    problems, docs, examples = [], {}, {}
    def report(file, line, detail):
        problems.append(f"{file}:{line} {detail}")

    for rel in ("LICENSE", ".gitattributes", ".github/workflows/validate.yml", "data/il_sources.md"):
        if not (ROOT / rel).is_file():
            report(rel, 1, "R01 缺少发布所需的授权、词表溯源或校验配置")
    for path in repository_texts(ROOT):
        if path.suffix == ".csv" and path.resolve() in external_inputs:
            continue
        rel = path.relative_to(ROOT)
        try:
            if path.suffix == ".md":
                docs[rel.as_posix()] = read_text(path)
            else:
                check_text_encoding(path)
        except (OSError, UnicodeError, ValueError) as err:
            report(rel, 1, str(err))
    alias_path = args.aliases or bundled_aliases
    tags, aliases = load_catalog(args.tags or bundled_tags, alias_path,
                                 requested_names(docs) if external_inputs else None,
                                 check_all_aliases=alias_path.resolve() == bundled_aliases.resolve())
    for file, body in docs.items():
        owned = next((k for k, (fname, _) in MODELS.items() if file == "references/" + fname), None)
        found, positives, structural = markdown(body, require_examples=bool(owned))
        for n, issue in structural:
            report(file, n, issue)
        for n, span in positives:
            for issue in il_tags(span, (), tags, aliases):
                report(file, n, issue)
            for code, pat in FORBIDDEN.items():
                if re.search(pat, span, re.I):
                    report(file, n, code)
        for ex in found:
            if owned and (ex.target != owned or ex.id in examples):
                report(file, ex.line, "E04 示例 target 或 id 归属错误")
            if owned:
                examples[ex.id] = ex
            fields, allowed, training = declared_input(body, ex, tags)
            enabled = {normalized_switch(v) for v in split_declared(fields.get("显式开关", ""))}
            if (ex.triggers != allowed or not set(ex.training) <= set(training) or
                    {normalized_switch(s) for s in ex.switches} != enabled):
                report(file, ex.line, "A05 示例声明与本节真实输入的触发词、训练词或开关冲突")
            for issue in validate_example(ex, tags, aliases, fields):
                report(file, ex.line, issue)
        if owned:
            for missing in sorted(REQUIRED[owned] - {ex.id for ex in found}):
                report(file, 1, "E05 缺失标准示例 " + missing)

    built = render_all(ROOT)
    expected_files = {spec[1] for spec in MODELS.values()} | {DIFF}
    actual_files = {p.name for p in (ROOT / "dist").iterdir() if p.is_file()}
    for name in sorted((actual_files ^ expected_files) | (set(built) ^ expected_files)):
        report("dist/" + name, 1, "D05 缺少/多余发布文件")
    for name in sorted(expected_files & set(built) & actual_files):
        path = ROOT / "dist" / name
        if path.read_bytes() != built[name].encode("utf-8") or not built[name].endswith("\n") or built[name].endswith("\n\n"):
            report("dist/" + name, 1, "D06 与源编译字节/末尾 LF 不一致")
        body = docs.get("dist/" + name, "")
        for issue in inspect_product(name, body):
            report("dist/" + name, 1, issue)
        for ex in examples.values():
            if name == MODELS[ex.target][1] and body.count(ex.payload) != 1:
                report("dist/" + name, 1, "D07 标准示例应内嵌一次 " + ex.id)

    total, failures = run_cases(markdown, validate_example, inspect_product, Example, tags, aliases, examples,
                                docs, load_catalog=load_catalog)
    for case, reason in failures:
        report("regression/" + case, 1, reason)
    try:
        anchor = examples.get("il-anchor")
        if not anchor or len(anchor.triggers) < 2:
            raise ValueError("无法按正例声明取得元数据回归的匿名触发词")
        metadata_total = run_metadata_regressions(anchor.triggers)
        if not isinstance(metadata_total, int) or metadata_total <= 0:
            report("regression/元数据清洗", 1, "未运行元数据断言")
    except AssertionError as err:
        report("regression/元数据清洗", 1, str(err))
    if problems:
        for msg in problems:
            print("[FAIL]", msg)
        return 1
    print(f"[PASS] 源规范、Markdown 围栏、UTF-8/LF；{len(examples)} 个标准示例的语法、禁词及 IL 词表")
    print("[PASS] 四轮复核卡与目标隔离；4/4 份 dist 内存重编字节一致")
    print(f"[PASS] 元数据清洗 {metadata_total} 项断言")
    print(f"[PASS] 锚定、裁切/朝向、Diff、标签及负样例 {total} 项断言（依据标注事实）")
    return 0


if __name__ == "__main__":
    configure_cli_output()
    try:
        sys.exit(main())
    except (OSError, ValueError, IndexError, KeyError, TypeError, ImportError, csv.Error) as err:
        print(f"[FAIL] 校验输入或编译契约错误 {err}", file=sys.stderr)
        sys.exit(1)

