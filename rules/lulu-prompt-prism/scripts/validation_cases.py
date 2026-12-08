"""Paired positive/negative regression cases for the published text contracts.

The visibility oracle consumes human-labeled facts. It does not infer pixel facts or run a VLM.
"""
from dataclasses import dataclass, field, replace
from io import StringIO
import re


@dataclass(frozen=True)
class Feature:
    words: str
    slot: str
    region: str | None = None
    surface: str = "either"
    eye: str = ""
    covers_eye: str = ""
    touches: str = ""


@dataclass(frozen=True)
class View:
    crop: str
    torso: str
    head: str
    # Explicit evidence for a detail or a region: visible, hidden, or unknown.
    observations: dict[str, str] = field(default_factory=dict)


SLOT_HEADER = "| 槽位 | 本次条件 | 条件成立 | 其余情况 |"
DIFF_KEEP = "已正确替换的身份和默认服不得回滚成原角色"
EXPECTED_RULES = {
    "身份": ("允许换身份且有角色触发词或身份描述", "目标块", "原图"),
    "衣装及配饰": ("允许换装且默认服装含穿戴描述", "目标块", "原图"),
    "体型": ("允许换体型且有体型声明", "目标块", "原图"),
    "手与穿戴的接触": ("替换穿戴使原接触点消失", "解除旧接触，保留手位和指形", "保留原接触"),
    "Diff 复核": ("已按本表正确换角或换装", DIFF_KEEP, "逐槽核对上表基准"),
}


def slot_table(text):
    """Read the decision cells that are actually delivered to the prompt reader."""
    blocks = text.split(SLOT_HEADER + "\n|---|---|---|---|\n")
    if len(blocks) != 2:
        return {}
    rows = {}
    for line in blocks[1].splitlines():
        if not line.startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 4 or cells[0] in rows:
            return {}
        rows[cells[0]] = tuple(cells[1:])
    return rows


def split_declared(value):
    return tuple(dict.fromkeys(t.strip() for t in re.split("[,，]", value) if t.strip()))


def anchor_active(fields):
    return any(split_declared(fields.get(key, "")) for key in ("触发词", "角色公共描述", "服装触发词", "默认服装"))


def outfit_parts(value, explicit, tags, roles=(), confirmed_custom=()):
    """A fixture with a declared outfit or an embedded custom identifier in first position."""
    parts = list(split_declared(value))
    triggers = list(split_declared(explicit))
    if parts:
        token = parts[0]
        if token in triggers:
            parts.pop(0)
        elif (token.lower().replace(" ", "_") not in tags and
              (token in confirmed_custom or any(token.startswith(role + "_") for role in roles)) and
              re.fullmatch(r"[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+", token)):
            triggers.append(parts.pop(0))
    return tuple(triggers), tuple(parts)


def target_figure(people, position, gender=None):
    # (stable anchor, primary, gender); tied candidates always stay unresolved.
    if position:
        matches = [p for p in people if p[0] == position]
    else:
        matches = [p for p in people if p[1]]
        if not matches:
            matches = list(people)
        same_gender = [p for p in matches if p[2] == gender]
        matches = same_gender or matches
    return matches[0][0] if len(matches) == 1 else None


def visible(feature, view):
    evidence = view.observations.get(feature.words, view.observations.get(feature.region))
    if evidence is not None:
        return evidence == "visible"
    if feature.region is None:
        return True  # independently observed scene, geometry, or whole-subject fact
    rank = {"head": 0, "torso": 1, "thigh": 2, "foot": 3}
    if rank[feature.region] > rank[view.crop]:
        return False
    face = view.head if feature.region == "head" else view.torso
    return feature.surface == "either" or face == feature.surface


def target_facts(rules, reference, appearance, clothing, view, *, scope=("identity", "wear", "body"),
                 role_trigger=False, full_block=False):
    """Apply published decisions to the labeled facts for one selected subject."""
    declared = {
        "identity": ("身份", role_trigger or any(f.slot == "identity" for f in appearance)),
        "wear": ("衣装及配饰", bool(clothing)),
        "body": ("体型", any(f.slot == "body" for f in appearance)),
    }
    take_over = set()
    for slot, (label, filled) in declared.items():
        row = rules.get(label)
        if row and row[1 if filled and slot in scope else 2] == "目标块":
            take_over.add(slot)
    targets = [f for f in (*appearance, *clothing) if f.slot in take_over]
    covered = {f.covers_eye for f in targets if f.covers_eye}
    garment_parts = {f.words for f in clothing}
    contact_rule = rules.get("手与穿戴的接触", ())

    def can_show(item):
        return item.eye not in covered and visible(item, view)

    kept = []
    for item in reference:
        if item.slot in take_over or not can_show(item):
            continue
        lost_contact = "wear" in take_over and item.touches and item.touches not in garment_parts
        if lost_contact and contact_rule and contact_rule[1] == "解除旧接触，保留手位和指形":
            continue
        kept.append(item)
    unresolved = tuple(f.words for f in targets if not can_show(f))
    kept.extend(f for f in targets if can_show(f) or full_block)
    return kept, unresolved


def slot_diff(baseline, rendered):
    """Compare labeled facts for each slot of the chosen compilation baseline and a test image."""
    return {slot: (baseline.get(slot, ()), rendered.get(slot, ()))
            for slot in baseline.keys() | rendered.keys() if baseline.get(slot, ()) != rendered.get(slot, ())}


def compiled_slots(facts):
    by_slot = {}
    for fact in facts:
        by_slot.setdefault(fact.slot, []).append(fact.words)
    return {key: tuple(value) for key, value in by_slot.items()}


def example_section(body, ex):
    before = "\n".join(body.splitlines()[:ex.line - 1])
    return re.split(r"(?m)^#{1,4} ", before)[-1]


def declared_input(body, ex, tags):
    """Derive this example's selected identifiers and training words from its user input."""
    inputs = re.findall(r"(?m)^\x60{3}input\n([\s\S]*?)^\x60{3}\s*$", example_section(body, ex))
    if not inputs:
        return {}, (), ()
    fields = dict(re.findall(r"(?m)^([^：:\n]+)[：:]([^\n]*)$", inputs[-1]))
    roles = split_declared(fields.get("触发词", ""))
    outfits, clothing = outfit_parts(fields.get("默认服装", ""), fields.get("服装触发词", ""), tags, roles)
    appearance = split_declared(fields.get("角色公共描述", ""))
    # A scope instruction in the actual input can narrow a complete preset. Examples
    # or surrounding explanatory prose never authorize a character or outfit.
    instructions = {re.sub(r"[\s,，。]", "", line) for line in inputs[-1].splitlines()}
    head_only = bool(instructions & {"只换头", "只换头保原衣", "只换头保留原衣"})
    outfit_only = bool(instructions & {"只换衣", "只换衣保原脸", "只换衣保留原脸"})
    if head_only and outfit_only:
        raise ValueError(f"{ex.id}: 示例输入的身份与衣装替换范围冲突")
    if head_only:
        outfits, clothing = (), ()
    if outfit_only:
        roles, appearance = (), ()
    return fields, tuple(dict.fromkeys((*roles, *outfits))), (*appearance, *clothing)


# Independent facts from the ten published scene contracts. Keep Chinese evidence
# and the corresponding English group together so that swapping people is detectable.
SCENE_FACTS = {
    "il-a": (
        ("成人女性独坐", "1girl, solo"), ("齐刘海、蓝眼", "blunt bangs, blue eyes"),
        ("一手搭在自己腿上", "hand on own thigh"),
    ),
    "il-b": (
        ("左侧女性浅灰长直发、蓝眼", "grey hair, long hair, straight hair, blue eyes"),
        ("右侧男性短黑发、金黄色眼睛", "short hair, black hair, yellow eyes"),
        ("女子右手握男子左手", "holding hands"),
    ),
    "il-anchor": (
        ("一名独处的成年女性", "1girl, solo"),
        ("右眼被头发遮住", "hair over one eye"), ("露出的左眼为红色", "red eyes"),
    ),
    "anima-a": (
        ("成人女性独坐", "1girl, solo"), ("齐刘海、蓝眼", "blunt bangs, blue eyes"),
        ("一手搭在自己大腿上", "hand on own thigh"),
    ),
    "anima-b": (
        ("左侧女性银色长直发、蓝眼", "On the left, a woman with long straight silver hair, blue eyes"),
        ("右侧男性短黑发、金眼、肩宽", "On the right, a broad-shouldered man with short black hair and golden eyes"),
        ("男子左手握女子右手", "holds the woman's right hand with his left"),
    ),
    "anima-anchor": (
        ("一名独处的成年女性", "1girl, solo"),
        ("额发遮住右眼", "hair over right eye"), ("露出红色左眼", "red left eye"),
    ),
    "km-a": (
        ("躯干呈四分之三视角", "Her torso is in three-quarter view"),
        ("脸转向镜头", "her face turns toward the viewer"),
        ("右手搭在自己大腿上", "her right hand on her thigh"),
    ),
    "km-b": (
        ("左侧女性银色长直发、蓝眼", "The woman has long straight silver hair, blue eyes"),
        ("男子左手握女子右手", "His left hand holds the woman's right hand"),
        ("两人对视", "They look at each other"),
    ),
    "km-c": (
        ("中央男性较高", "a taller man in the center"), ("举右手挥手", "raises his right hand in a wave"),
        ("右手持纸杯，视线落在中央男子身上", "holds a paper cup in her right hand and looks at the man in the center"),
    ),
    "km-anchor": (
        ("一名独处的成年女性", "shows sample_char facing forward in the center"),
        ("额发遮住右眼", "It covers her right eye"), ("露出红色左眼", "her red left eye looks toward the viewer"),
    ),
}


# Only camera and crop facts actually expressed by these published examples.
SHOT_FACTS = {
    "anima-a": (("微俯拍", "from above"), ("画框底边到大腿中部", "cowboy shot")),
    "il-a": (("镜头略高", "from above"), ("大腿处裁切", "cowboy shot")),
    "il-b": (("腰线裁切", "upper body"),),
    "il-anchor": (("正面平视", "straight-on"), ("上半身居中", "upper body")),
    "km-a": (("微俯拍", "slightly elevated shot"), ("大腿中部裁切", "cropped at mid-thigh")),
    "km-b": (("平视", "eye-level"), ("腰以上入镜", "waist-up shot")),
    "km-c": (("横幅平视", "eye-level horizontal shot"), ("膝部以上入镜", "framed from the knees up")),
    "km-anchor": (("正面平视", "eye-level"), ("腰以上居中", "waist-up shot")),
}


def scene_fact_errors(ex, section):
    facts = SCENE_FACTS[ex.id] + SHOT_FACTS.get(ex.id, ())
    return [f"{source} → {english}" for source, english in facts
            if source not in section or english not in ex.payload]


def check_published_facts(check, examples, docs):
    for model, source_name in (("il", "illustrious-xl"), ("anima", "anima"), ("km", "krea2-moss")):
        body = docs.get(f"references/{source_name}-reverse.md", "")
        for ex in examples.values():
            if ex.target != model or ex.id not in SCENE_FACTS:
                continue
            section = example_section(body, ex)
            missing = scene_fact_errors(ex, section)
            check(f"{ex.id}-中英事实归属" + ("：" + "、".join(missing) if missing else ""), not missing)
            for source, english in SHOT_FACTS.get(ex.id, ()):
                changed = replace(ex, payload=ex.payload.replace(english, "", 1))
                check(f"{ex.id}-单删几何事实-{english}",
                      changed != ex and f"{source} → {english}" in scene_fact_errors(changed, section))
            if ex.id == "il-b":
                changed = replace(ex, payload=ex.payload.replace("blue eyes", "green eyes"))
                check("IL双人例-英文蓝眼改绿必须检出", bool(scene_fact_errors(changed, section)))


def check_publication_edges(check, markdown, validate_example, Example, catalog, aliases, load_catalog):
    def valid(target, payload, triggers=(), fields=None):
        ex = Example("probe", target, triggers, payload, 1)
        return not validate_example(ex, catalog, aliases, fields)

    short, long = "sample_char", "sample_char alt"
    triggers = (short, long)
    fields = {"触发词": ", ".join(triggers), "锚定目标位置": "观者右侧"}
    check("IL-有重叠的多项触发词按整项计数",
          valid("il", "1girl, solo, sample_char, sample_char alt", triggers))
    check("IL-多个触发词次序倒置须拒绝",
          not valid("il", "1girl, solo, sample_char alt, sample_char", triggers))
    check("IL-同一触发词重复须拒绝",
          not valid("il", "1girl, solo, sample_char, sample_char, sample_char alt", triggers))
    for scope, selected, descriptions in (
        ("只换头，保原衣", ("sample_char",), ("green hair",)),
        ("只换衣，保原脸", ("sample_char_default",), ("white coat",)),
    ):
        fence = chr(96) * 3
        body = "\n".join(("### 示例", fence + "input", scope, "触发词：sample_char",
                          "角色公共描述：green hair", "服装触发词：sample_char_default", "默认服装：white coat", fence))
        ex = Example("scope", "il", selected, "", len(body.splitlines()) + 1)
        _, allowed, training = declared_input(body, ex, catalog)
        check("完整目标输入按本次范围选择白名单和训练描述-" + scope,
              (allowed, training) == (selected, descriptions))
    for target, prefix in (
        ("anima", "2girls. "),
        ("km", "A photograph in an eye-level wide shot shows two women, one on the left and one on the right. "),
    ):
        phrase = "The woman on the right is sample_char, also called sample_char alt."
        check(target + "-不重叠最长匹配且归属正确", valid(target, prefix + phrase, triggers, fields))
        check(target + "-同词错绑左侧人物须拒绝",
              not valid(target, prefix + phrase.replace("on the right", "on the left"), triggers, fields))
        reversed_phrase = "The woman on the right is sample_char alt, also called sample_char."
        check(target + "-同人物多词次序倒置须拒绝", not valid(target, prefix + reversed_phrase, triggers, fields))
    for token in ("amazing quality", "1024x1024", "white dress (red bow)", "pixel art", "3d"):
        check("Anima-拒绝" + token, not valid("anima", "1girl, " + token + ", upper body"))
    check("IL-图库中合法但项目禁用的媒介",
          bool(validate_example(Example("probe", "il", (), "1girl, pixel art", 1),
                                dict(catalog, pixel_art=(0, False, 10)), aliases)))
    check("Krea/Moss-角色手别不能充当站位", not valid(
        "km", "A photograph in an eye-level waist-up shot shows a woman holding a cup in her right hand."))
    check("Krea/Moss-机位中的left不能抢占主体居中", valid(
        "km", "A photograph in an eye-level waist-up shot from the left shows a woman centered in the frame."))
    for fence in ("~~~", chr(96) * 4):
        bad = f"  {fence}text\nmasterpiece, (window:1.4)\n  {fence}\n"
        check("未标注的text围栏被拒绝-" + fence[0],
              any("E06" in issue for _, issue in markdown(bad, require_examples=True)[2]))

    if load_catalog is not None:
        class CsvText:
            def __init__(self, text):
                self.text = text

            def open(self, **kwargs):
                return StringIO(self.text)

        for name, cat, dep, count in (
            ("jacket", 4, "false", 12), ("jacket", 0, "true", 12), ("jacket", 0, "false", 0),
            ("amazing_quality", 0, "false", 12),
        ):
            tags_csv = CsvText(f"name,category,is_deprecated,post_count\n{name},{cat},{dep},{count}\n")
            alias_csv = CsvText(f"antecedent_name,consequent_name,status\nold_label,{name},active\n")
            try:
                load_catalog(tags_csv, alias_csv)
            except ValueError:
                rejected = True
            else:
                rejected = False
            check(f"别名目标校验-{name}/{cat}/{dep}/{count}", rejected)


def check_framing_cases(check, validate_example, Example, catalog):
    def probe(target, name, payload, code=None):
        errors = validate_example(Example("probe", target, (), payload, 1), catalog, {})
        passed = not errors if code is None else any(err.startswith(code + " ") for err in errors)
        check(f"{target}-{name}", passed)

    for target, crop, visible_feet, compatible, conflict in (
        ("il", "1girl, solo, cowboy shot", "1girl, solo, barefoot, full body",
         "1girl, solo, close-up, portrait", "1girl, solo, upper body, cowboy shot"),
        ("anima", "1girl, solo, cropped at mid-calf", "1girl, solo, bare feet, full body",
         "1girl, solo, close-up, portrait", "1girl, solo, upper body, cowboy shot"),
        ("km", "A photograph in an eye-level shot cropped at mid-calf shows a woman in the center.",
         "A photograph in an eye-level full-body shot shows a woman in the center with bare feet.",
         "A photograph in an eye-level close-up portrait shows a woman in the center.",
         "A photograph in an eye-level upper-body shot shows a woman in the center in a cowboy shot."),
    ):
        probe(target, "仅描述可见裁切", crop)
        probe(target, "全身入镜裸足可见", visible_feet)
        probe(target, "特写与肖像可并存", compatible)
        probe(target, "单人单景别上半身与大腿裁切互斥", conflict, "O02")
        if target == "km":
            feet_clauses = (crop + " She sits with her feet out of frame.", crop + " Her feet are out of frame.")
        else:
            feet_clauses = (crop + ", feet out of frame", crop + ", feet are out of frame")
        for label, payload in zip(("短语", "系动词"), feet_clauses):
            probe(target, "出框足部不写入英文-" + label, payload, "E08")

    for target in ("il", "anima"):
        probe(target, "多人单独裁切可不同", "2girls, upper body, cowboy shot")
    probe("anima", "同人多视图可分别取景", "1girl, solo, multiple views, upper body, cowboy shot")
    probe("km", "同人两画格可分别取景",
          "A photograph in an eye-level upper-body shot shows a woman in the center of the first panel. "
          "The second panel shows her in a cowboy shot.")
    probe("km", "两个人可分别取景",
          "A photograph in an eye-level upper-body shot shows a woman on the left, "
          "with another woman on the right in a cowboy shot.")
    probe("km", "省略重复人物名词仍为两人",
          "A photograph in an eye-level upper-body shot shows a woman on the left "
          "and another on the right in a cowboy shot.")
    probe("km", "后句引入另一人物可分别取景",
          "A photograph in an eye-level upper-body shot shows a woman on the left. "
          "A man on the right appears in a cowboy shot.")
    probe("km", "复述同一人物仍须核单一景别",
          "A photograph in an eye-level upper-body shot shows a woman in the center. "
          "The woman appears in a cowboy shot.", "O02")
    probe("anima", "前倾上身是姿态",
          "1girl, solo, leaning her upper body forward, looking at viewer, cowboy shot, indoors")
    probe("km", "前倾上身是姿态",
          "A photograph in an eye-level cowboy shot shows a woman in the center. She leans her upper body forward.")
    probe("km", "第二句身体姿态不能填充首句景别",
          "A photograph at eye level shows a woman in the center. She leans her upper body forward.", "K01")

    for camera in ("medium shot", "high-angle view"):
        probe("anima", "动作先于机位-" + camera, f"1girl, solo, sitting, {camera}, indoors")
        probe("anima", "动作不应晚于机位-" + camera, f"1girl, solo, {camera}, sitting, indoors", "O01")
        probe("anima", "独立背景不应早于机位-" + camera, f"1girl, solo, window, {camera}, indoors", "O01")
    probe("anima", "窗台可作动作支撑面",
          "1girl, solo, her forearms rest on the window sill, close-up, from above, warm light")
    probe("anima", "交叠前臂以窗台为支撑面",
          "1girl, solo, her forearms are crossed on the window sill, close-up, from above, warm light")
    probe("anima", "接触物之外的独立窗户仍是背景",
          "1girl, solo, her forearms rest on the window sill, window, close-up, from above, warm light", "O01")


def run_cases(markdown, validate_example, inspect_product, Example, tags, aliases, examples, docs, load_catalog=None):
    facts, failed = [], []
    def check(name, passed):
        facts.append(name)
        if not passed:
            failed.append((name, "实际输出不符合该项契约"))
    sample_catalog = {
        "1girl": (0, False, 5), "solo": (0, False, 4), "window": (0, False, 3),
        "ring_(object)": (0, False, 1), "old_tag": (0, True, 12), "empty": (0, False, 0),
        "white_dress": (0, False, 4), "o_o": (0, False, 8),
        "notebook": (0, False, 7), "from_above": (0, False, 8), "sitting": (0, False, 7),
        "2girls": (0, False, 3), "barefoot": (0, False, 5), "full_body": (0, False, 5),
        "upper_body": (0, False, 5), "cowboy_shot": (0, False, 5),
        "close-up": (0, False, 5), "portrait": (0, False, 5),
    }
    synonym = {"former": "window"}
    def accepted(value):
        return not validate_example(Example("probe", "il", (), value, 1), sample_catalog, synonym)
    check("IL-括号转义/表情下划线/词界notebook", accepted(r"1girl, solo, ring \(object\), o_o, notebook"))
    for label, value in {
        "未转义": "ring (object)", "双反斜线": r"ring \\(object\\)", "权重": "(window:1.2)",
        "未知词": "invented object", "弃用": "old tag", "零计数": "empty",
        "活动别名": "former", "词内下划线": "white_dress", "分隔符": "1girl,solo", "顺序漂移": "from above, sitting",
    }.items():
        check("IL-拒绝" + label, not accepted(value))
    for bad in ("masterpiece", "best quality", "score_7", "safe", "8k", "cinematic", "painterly", "@artist",
                "no shoes", "not visible", "without shoes", "none", "(shirt:1.2)", "<lora:old:1>"):
        ex = Example("probe", "anima", (), "1girl, " + bad, 1)
        check("全局禁项-" + bad, bool(validate_example(ex, sample_catalog, synonym)))
    check("说明中的禁例不误报", not markdown("禁止 \x60masterpiece\x60 和 \x60no\x60。")[2])
    check("Anima-拒绝隐式括号强调", bool(validate_example(Example("probe", "anima", (), "1girl, (coat)", 1), sample_catalog, synonym)))
    check("Krea/Moss-完整首句", not validate_example(Example("probe", "km", (), "A photograph in an eye-level wide shot shows a car on the left.", 1), sample_catalog, synonym))
    for label, prose in (("无谓语", "A photograph in an eye-level wide shot, a car on the left."),
                         ("无机位", "A photograph in a wide shot shows a car on the left."),
                         ("站位提前", "A photograph on the left shows a car in an eye-level wide shot.")):
        check("Krea/Moss-" + label, bool(validate_example(Example("probe", "km", (), prose, 1), sample_catalog, synonym)))
    check("可空触发词-仅给公共外貌仍启用", anchor_active({"触发词": " ,", "角色公共描述": "green hair"}))
    check("全空锚定字段不启动", not anchor_active({"触发词": " ,", "默认服装": " ", "锚定目标位置":"左侧"}))
    for label, prompt in (("关系句跑到景别后", "1girl, 1boy, upper body. The man holds her hand. indoors"),
                          ("重复牵手", "1girl, 1boy, holding hands. The man holds her hand. upper body, indoors")):
        check("Anima-" + label, bool(validate_example(Example("probe", "anima", (), prompt, 1), sample_catalog, synonym)))
    both = "2girls. On the left, a woman has blue eyes. On the right, a woman with blue eyes holds a cup. upper body, indoors"
    check("不同角色相同属性允许重复", not validate_example(Example("probe", "anima", (), both, 1), sample_catalog, synonym))
    ticks = chr(96) * 3
    nested = "\n".join([ticks + "markdown", ticks + "text", "prompt", ticks, ticks])
    check("围栏-错嵌套", bool(markdown(nested)[2]))
    check("围栏-四层包三层", not markdown(nested.replace(ticks + "markdown", ticks + chr(96) + "markdown") + chr(96))[2])
    expected_meta = '<!-- example {"id":"probe","target":"il","triggers":[]} -->'
    swallowed = "\n".join([ticks, expected_meta, ticks + "text", "ok", ticks])
    check("围栏-吃掉示例即使EOF闭合", bool(markdown(swallowed)[2]))

    # Parse the exact table used for directory clients and packaged with all four pastable prompts.
    rules_source = docs.get("references/multi-round-audit.md", "")
    rules = slot_table(rules_source)
    check("槽位基准表-实际维护源的条件与两种决定", rules == EXPECTED_RULES)
    rollback = rules_source.replace(DIFF_KEEP, DIFF_KEEP.replace("不得回滚", "必须回滚"))
    check("Diff-倒置实际规则表必须被拒绝", rollback != rules_source and slot_table(rollback) != EXPECTED_RULES)

    def words_for(reference, appearance, clothing, view, **options):
        kept, unresolved = target_facts(rules, reference, appearance, clothing, view, **options)
        return tuple(f.words for f in kept), unresolved

    reference = [Feature("blue eyes", "identity", "head"), Feature("old earrings", "wear", "head"), Feature("coat", "wear", "torso"),
                 Feature("cup in left hand", "prop", "torso"), Feature("broad shoulders", "body", "torso"),
                 Feature("seated", "pose"), Feature("left of frame", "geometry"), Feature("window", "scene"),
                 Feature("right eye winking", "expression", "head", "front", eye="right"),
                 Feature("faint smile", "expression", "head", "front")]
    target = [Feature("red left eye", "identity", "head", "front", eye="left"),
              Feature("hair over right eye", "identity", "head", "front", covers_eye="right"),
              Feature("mint green hair", "identity", "head")]
    clothes = [Feature("white collar", "wear", "torso", "front"), Feature("front ribbon bow", "wear", "torso", "front"), Feature("back zipper", "wear", "torso", "back"),
               Feature("thigh strap", "wear", "thigh"), Feature("ankle shoes", "wear", "foot")]
    front = View("torso", "front", "front")
    rear = View("torso", "back", "back")
    words, pending = words_for(reference, target, clothes, front)
    check("前视上半身-筛旧身份首饰鞋腿后背", set(words).isdisjoint({"blue eyes", "old earrings", "coat", "back zipper", "thigh strap", "ankle shoes"}))
    check("前视上半身-保可见单眼/持物/空间/体型", {"red left eye", "hair over right eye", "cup in left hand", "broad shoulders", "left of frame", "window", "white collar"} <= set(words))
    check("固有遮右眼-过滤原图右眼眨眼并保留嘴角和姿态", "right eye winking" not in words and
          {"hair over right eye", "red left eye", "faint smile", "seated"} <= set(words))
    check("默认服装为空-只接管身份", {"coat", "old earrings", "cup in left hand"} <= set(words_for(reference, target, [], front)[0]))
    declared_body = Feature("slender build", "body", "torso")
    check("体型有声明才覆盖", "broad shoulders" not in words_for(reference, [*target, declared_body], [], front)[0])
    head_only, _ = words_for(reference, [*target, declared_body], clothes, front, scope=("identity",))
    check("完整预设仅换头-锁原衣与体型", {"red left eye", "coat", "old earrings", "broad shoulders"} <= set(head_only)
          and {"blue eyes", "white collar", "slender build"}.isdisjoint(head_only))
    clothing_only, _ = words_for(reference, [*target, declared_body], clothes, front, scope=("wear",))
    check("完整预设仅换衣-保持原脸体型表情", {"blue eyes", "right eye winking", "white collar", "broad shoulders"} <= set(clothing_only)
          and {"red left eye", "coat", "slender build"}.isdisjoint(clothing_only))
    check("仅有衣装字段-原身份保留", words_for(reference, [], clothes, front)[0] == clothing_only)
    check("仅有角色触发词-替换身份但保原衣体型", set(words_for(reference, [], [], front, role_trigger=True)[0])
          == {f.words for f in reference if f.slot != "identity"})
    check("仅服装触发无穿戴描述-激活但原衣与身份继续", anchor_active({"服装触发词": "sample_char_default"})
          and set(words_for(reference, [], [], front)[0]) == {f.words for f in reference})
    body_only, _ = words_for(reference, [declared_body], [], front)
    check("仅体型声明-身份穿戴继承", {"blue eyes", "coat", "slender build"} <= set(body_only) and "broad shoulders" not in body_only)
    back_words, _ = words_for(reference, target, clothes, rear)
    check("纯背面-滤瞳色眼部遮挡前领领结保背拉链", {"white collar", "front ribbon bow", "red left eye", "hair over right eye"}.isdisjoint(back_words) and "back zipper" in back_words)
    turned, _ = words_for(reference, target, clothes, replace(rear, head="front"))
    check("回头-头向与躯干分开裁决", {"back zipper", "red left eye", "hair over right eye"} <= set(turned)
          and {"white collar", "right eye winking"}.isdisjoint(turned))
    thigh, _ = words_for(reference, target, clothes, replace(front, crop="thigh"))
    check("大腿中部-绑带留脚踝鞋删", "thigh strap" in thigh and "ankle shoes" not in thigh)
    knees = replace(front, observations={"thigh strap": "visible", "ankle shoes": "visible"})
    check("半身抱膝-确实抬到胸前的腿带和鞋均保留", {"thigh strap", "ankle shoes"} <= set(words_for(reference, target, clothes, knees)[0]))
    oblique = replace(front, torso="oblique", observations={"front ribbon bow": "visible", "white collar": "unknown"})
    angled, _ = words_for(reference, target, clothes, oblique)
    check("前斜身-前领结可见不推背中拉链或未知衣领", "front ribbon bow" in angled and {"back zipper", "white collar"}.isdisjoint(angled))
    occluded = replace(front, observations={"head": "hidden"})
    masked, _ = words_for(reference, target, clothes, occluded)
    check("遮脸持杯-面部被遮仍保留持杯坐姿站位环境", {"red left eye", "faint smile", "hair over right eye"}.isdisjoint(masked)
          and {"cup in left hand", "seated", "left of frame", "window"} <= set(masked))
    locked, pending = words_for(reference, target, clothes, front, full_block=True)
    check("原样锁定-保留全块并逐项待复核", {"thigh strap", "ankle shoes", "back zipper"} == set(pending) and set(pending) <= set(locked))
    check("对照组-显式开关才允许画外词", set(pending).isdisjoint(words))
    rear_locked, rear_pending = words_for(reference, target, clothes, rear, full_block=True)
    check("背面全块锁-眼部训练词具名待复核，旧眨眼仍剔除", {"red left eye", "hair over right eye"} <= set(rear_pending)
          and set(rear_pending) <= set(rear_locked) and "right eye winking" not in rear_locked)
    people = [("left", False, "female"), ("right", True, "female")]
    check("多人显式定位", target_figure(people, "left") == "left")
    check("无显式定位-主主体", target_figure(people, None) == "right")
    check("主主体并列-可辨性别/无歧义", target_figure([("left", True, "female"), ("right", True, "male")], None, "male") == "right")
    check("无人或定位不存在-不换角", target_figure([], None) is None and target_figure(people, "rear") is None)
    check("多人无可辨主次-不盲选", target_figure([("left", True, "female"), ("right", True, "female")], None) is None)
    # Mode 3 uses reference geometry + target identity + selected clothing, including the empty-clothing branch.
    goal_slots = compiled_slots(target_facts(rules, reference, target, clothes, front)[0])
    test_slots = dict(goal_slots, prop=())
    check("Diff-新身份与已换装不回滚只修持物", "blue eyes" not in goal_slots["identity"] and
          "red left eye" in goal_slots["identity"] and "white collar" in goal_slots["wear"] and
          slot_diff(goal_slots, test_slots) == {"prop": (("cup in left hand",), ())})
    check("Diff-旧服残留须报错", slot_diff(goal_slots, dict(goal_slots, wear=("old earrings", "coat"))) ==
          {"wear": (("white collar", "front ribbon bow"), ("old earrings", "coat"))})
    blank_costume_goal = compiled_slots(target_facts(rules, reference, target, [], front)[0])
    check("Diff-未给默认服继续参考穿戴", slot_diff(blank_costume_goal, dict(goal_slots, wear=("old earrings", "coat"))) == {})

    grasp = [Feature("skirt hem", "wear", "torso"), Feature("right fingers pinched at waist", "pose", "torso"),
             Feature("pinching skirt hem", "contact", "torso", touches="skirt hem"), Feature("cup in left hand", "prop", "torso")]
    new_wear = [Feature("bodysuit", "wear", "torso")]
    repaired = compiled_slots(target_facts(rules, grasp, [], new_wear, front)[0])
    check("换掉裙摆及Diff-解开失效接触并保留手位指形与杯", repaired == {
        "wear": ("bodysuit",), "pose": ("right fingers pinched at waist",), "prop": ("cup in left hand",)})
    check("新穿戴仍有原接触点或仅换头-继续接触", "pinching skirt hem" in words_for(grasp, [], grasp[:1], front)[0]
          and "pinching skirt hem" in words_for(grasp, target, new_wear, front, scope=("identity",))[0])

    for model in ("il", "anima", "km"):
        ex = examples.get(model + "-anchor")
        check(model + "-正式目标声明", bool(ex and len(ex.triggers) >= 2))
        if ex is None or len(ex.triggers) < 2:
            continue
        char, outfit = ex.triggers[:2]
        check(model + "-多个触发词保序及尾逗号", split_declared(f" {char}，{outfit},,") == (char, outfit))
        check(model + "-可空多词", split_declared("，, ") == ())
        check(model + "-普通服装首项不误认", outfit_parts("white_dress, skirt", "", sample_catalog) == ((), ("white_dress", "skirt")))
        check(model + "-声明的服装触发词优先", outfit_parts(f"{outfit}, white dress", outfit, sample_catalog) == ((outfit,), ("white dress",)))
        check(model + "-自定义服装标识", outfit_parts(f"{outfit}, white dress", "", sample_catalog, [char]) == ((outfit,), ("white dress",)))
        check(model + "-未知多词不凭下划线授信", outfit_parts("unfamiliar_sports_jacket", "", sample_catalog, [char])[0] == ())
        undeclared = replace(ex, triggers=tuple(t for t in ex.triggers if t != char))
        check(model + "-仅在原始来源出现的同名标识不获豁免", bool(validate_example(undeclared, tags, aliases)))
        check(model + "-声明不豁免质量禁项", bool(validate_example(replace(ex, payload=ex.payload + ", masterpiece", triggers=(*ex.triggers, "masterpiece")), tags, aliases)))
        check(model + "-非法下划线保留篡改能被抓出", bool(validate_example(replace(ex, payload=ex.payload.replace(outfit, outfit.replace("_", " "))), tags, aliases)))
        # Re-read the actual golden English. The approved anchor example is centered, front upper body.
        check(model + "-金样关键身份服装", all(re.search(pat, ex.payload, re.I) for pat in
              (r"\bhair\b", r"\bred\b", r"\b(?:gloves?|gloved)\b", r"\bbodysuit\b")))
        invisible = re.compile(r"\b(?:ankles?|thighs?|leg straps?|shoes?|heels?|back (?:seam|zipper)|back zipper|rear zipper)\b", re.I)
        check(model + "-金样不含不可见腿鞋后背", not invisible.search(ex.payload))
        if model in {"il", "anima"}:
            ts = ex.payload.split(", ")
            check(model + "-数量/角色/外貌/服触发顺序", char in ts and outfit in ts and ts.index(char) >= 1
                  and ts.index(char) < next((i for i, t in enumerate(ts) if "hair" in t), 0) < ts.index(outfit))
        if model == "il":
            synthetic = dict(sample_catalog, **{char: (4, False, 20)})
            ordinary = Example("ordinary", "il", (), "1girl, " + char.replace("_", " "), 1)
            check("普通IL-类别4不获豁免", any(problem.startswith("IL06") for problem in validate_example(ordinary, synthetic, synonym)))
        if model in {"anima", "km"}:
            check(model + "-遮右眼与红左眼", bool(re.search(r"(?:cover\w* (?:her |the )?(?:right eye)|hair over (?:her )?right eye)", ex.payload, re.I))
                  and bool(re.search(r"red left eye|left eye (?:is|appears) red|left red eye", ex.payload, re.I)))

        # Cross-check the example's declaration against the actual adjacent user input, not its label alone.
        spec_file = {"il":"illustrious-xl", "anima":"anima", "km":"krea2-moss"}[model]
        body = docs.get("references/" + spec_file + "-reverse.md", "")
        fields, authorized, _ = declared_input(body, ex, tags)
        if fields:
            check(model + "-白名单仅来自用户五字段", authorized == ex.triggers)
        else:
            check(model + "-缺少可核对的实际输入", False)
        if model == "km":
            portrait = replace(ex, payload=ex.payload.replace("waist-up shot", "upper-body shot", 1))
            check("Krea/Moss-目标触发词作主语且只有一种景别", portrait != ex and
                  not validate_example(portrait, tags, aliases, fields))
            conflict = replace(portrait, payload=portrait.payload + " The camera frames her in a cowboy shot.")
            issues = validate_example(conflict, tags, aliases, fields)
            check("Krea/Moss-目标触发词作主语仍拒绝冲突景别", {e.split()[0] for e in issues} == {"O02"})
    # Both switches preserve the ordinary IL catalog gate. Only declared triggers bypass it.
    training = ("layered ends turned toward the viewer",)
    strict = Example("probe", "il", (), "1girl, solo, " + training[0], 1, (), training)
    check("常规IL禁自由训练短语", bool(validate_example(strict, sample_catalog, synonym)))
    check("仅锁定全块-IL语法仍严格", bool(validate_example(replace(strict, switches=("原样锁定全词块",)), sample_catalog, synonym)))
    raw = replace(strict, switches=("目标 LoRA 原词直出",))
    check("显式目标原词直出-拒绝已声明但库外的训练短语", bool(validate_example(raw, sample_catalog, synonym)))
    raw_name = replace(raw, training=("white_dress",), payload="1girl, white_dress")
    check("显式目标原词直出-允许已核实的目标训练词原拼写", not validate_example(raw_name, sample_catalog, synonym))
    check("显式原词直出-弃用与零计数仍拒绝", all(validate_example(
        replace(raw, training=(term,), payload="1girl, " + term), sample_catalog, synonym) for term in ("old_tag", "empty")))
    check("显式原词直出-不接受非目标短语", bool(validate_example(replace(raw, payload=raw.payload + ", unlisted new phrase"), sample_catalog, synonym)))
    check("目标原词直出-质量红线仍生效", bool(validate_example(replace(raw, training=("masterpiece",), payload="1girl, masterpiece"), sample_catalog, synonym)))
    native_crop = replace(raw, training=("upper_body", "cowboy_shot"))
    for item in native_crop.training:
        single = replace(native_crop, payload="1girl, solo, " + item)
        check("IL直出-合规单一景别-" + item, not validate_example(single, sample_catalog, synonym))
    for framing in ("upper_body, cowboy_shot", "upper body, cowboy_shot"):
        conflict = replace(native_crop, payload="1girl, solo, " + framing)
        issues = validate_example(conflict, sample_catalog, synonym)
        check("IL直出-合规拼写不豁免景别冲突-" + framing, {e.split()[0] for e in issues} == {"O02"})
    # Identical images do not authenticate an illegal old prompt or supply a reason to rewrite legal tokens.
    il_sample = examples.get("il-a")
    if il_sample:
        old = replace(il_sample, payload=il_sample.payload + ", (window:1.2)")
        check("Diff-画面无偏差仍报旧稿违规", bool(validate_example(old, tags, aliases)) and not validate_example(il_sample, tags, aliases))
        check("Diff-只删非法词后合法槽位逐字不变", old.payload.removesuffix(", (window:1.2)") == il_sample.payload)
    # Source contracts must be delivered to every execution surface, including the standalone Diff entry.
    for file, body in docs.items():
        if not file.startswith("dist/"):
            continue
        if file != "dist/mode3_diff_repair.md":
            foreign = "Krea2" if file.endswith("to_illustrious_xl.md") else "IllustriousXL"
            check(file + "-注入异模能检出", any(m.startswith("D03") for m in inspect_product(file[5:], body + "\n" + foreign)))
        check(file + "-注入本地路径能检出", any(m.startswith("D02") for m in inspect_product(file[5:], body + "\nreferences/model.md")))
        required_concepts = [
            ("声明来源及默认服", ("角色公共描述", "服装触发词", "默认服装", "锚定目标位置")),
            ("视觉裁剪与用户锁", ("原样锁定全词块", "待复核", "大腿", "背面")),
            ("来源角色与确认的服装", ("图", "目标", "服装")),
            ("批量与三准三禁", ("逐张", "三准三禁")),
        ]
        for label, concepts in required_concepts:
            check(file + "-" + label, all(word in body for word in concepts))
        check(file + "-实际组装的槽位决策表", slot_table(body) == EXPECTED_RULES)
        diff_section = body.partition("## Mode 3 · 两图局部 Diff")[2].split("\n## ", 1)[0]
        for label, clause in (
            ("一对图一次任务", "一对图＝一次任务＝一张顶部卡和一份完整英文，两对起才批量"),
            ("缺输入时暂停", "缺少任一图、图打不开或缺旧英文时，在卡中列明缺项、将依赖它的轮次记为待复核，暂停交付第 8 段"),
            ("缺块时冻结", "缺原目标块时冻结身份与衣装槽，只诊断可核实的构图、手势、背景"),
            ("缺块时暂停英文", "请求补回原块，暂停完整第 8 段"),
            ("基准引用", "按槽位基准表组合参考结构与已授权的目标设定"),
            ("清理违规", "即便两图无偏差，仍须清掉旧稿违规"),
        ):
            check(file + "-Diff-" + label, clause in diff_section)

    check_framing_cases(check, validate_example, Example, sample_catalog)
    check_published_facts(check, examples, docs)
    check_publication_edges(check, markdown, validate_example, Example, tags, aliases, load_catalog)
    return len(facts), failed

