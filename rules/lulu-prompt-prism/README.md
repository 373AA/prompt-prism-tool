# LuLu棱镜提示词转换器 (LuLu PromptPrism)

从[中文使用手册](USAGE.md)开始，按场景选择粘贴版、填写角色块，或对照原图和成品局部修词。

用一张或多张参考图生成英文正向提示词，支持 IllustriousXL、Anima、Krea2 和 Moss。每个任务先输出中文【参数与四轮强取证复核卡】。Mode 1/2 按原图出卡，Mode 3 按原图与成品图的配对出卡。支持原提示词、WebUI / Forge PNG Info、Civitai 复制块、ComfyUI JSON 和 NovelAI 元数据。

## 选择入口

| 用途 | 输入与用法 |
|---|---|
| 支持 Agent Skill 的客户端 | 导入包含 [SKILL.md](SKILL.md) 与 [references](references/) 的项目目录，附图并指定目标底模 |
| 网页 AI 直接粘贴 | 上传原图、粘贴一个目标文件全文，填写文末输入区。分别使用 [IllustriousXL](dist/to_illustrious_xl.md)、[Anima](dist/to_anima.md) 或 [Krea2 / Moss 共用版](dist/to_krea2_moss.md) |
| Mode 1 跨模转换 | 参考图＋原词或图像生成元数据。R1 先冻结原图，R2 再对账 |
| Mode 2 纯图反推 | 只需参考图。多张原图请逐张编号；每张分别出卡及八段，最后报告横向检查结果 |
| Mode 3 局部修词 | 使用 [独立 Diff 版](dist/mode3_diff_repair.md) 或对应目标版，指定底模，附图 1 原图、图 2 成品及上一轮完整英文。已换角时沿用已确认的目标块。输入齐全后每对交付一卡、差异诊断、变更清单和一份最终英文，两对起才批量 |

四轮依次冻结盲审快照、精扫与校准固有色、对抗排雷与回查、终审语法与盲画回译。无法确认的细节在卡中单列 `待复核`。复杂遮挡、精确手势和多人属性归属需要逐图核对。

## 更换为指定角色

填写目标角色块时，可指定观者位置，触发词可空或多个。本次明确的替换范围优先。只换头时保留参考图衣装与体格，只换衣时继承原脸与头发。原图的裁切、手位、指形、手持道具、背景与光影继续作为基准。捏住的旧裙摆随换装消失时，解除旧接触点并保留手势。无人图跳过锚定并登记原因。

- `原样锁定全词块` 是可见性开关：保留目标块中原本应因裁切、朝向或遮挡删去的描述，在待复核注明构图风险。
- IL 的 `目标 LoRA 原词直出` 只让本次训练字段中已查实的在用 `category=0` 常规词保留原拼写（含规范库名下划线），其余描述仍走三阶降级。只有目标块中获准的角色和服装触发词可跳过普通查表，两个开关均保留全局禁项。
- 每份模型规范均附脱敏训练输入、可见性条件和最终英文。共享 Krea2/Moss 示例同时适用于两者。

## 维护与自检

Python 3.11 或更高版本，仅使用标准库。在项目根目录运行：

```bash
python scripts/build_dist.py
python -B scripts/validate_repo.py
```

第一条从源码生成四个发布文件。第二条只读、默认离线，校验格式示例、标签状态、锚定契约、防漏反例、Markdown 围栏、目标隔离及成品字节。仅检查构建同步可执行 `python -B scripts/build_dist.py --check`。PR 自动执行同一离线校验。

| 项目位置 | 维护内容 |
|---|---|
| [USAGE.md](USAGE.md) | 日常操作步骤、填写范例与本地维护命令 |
| [SKILL.md](SKILL.md) | 输入识别、来源清洗、锚定字段、中文八段和输入栏 |
| [references/multi-round-audit.md](references/multi-round-audit.md) | 四轮卡、三准三禁、身份与衣装接管规则表、Diff 与批量收尾 |
| [references/](references/) | [IllustriousXL](references/illustrious-xl-reverse.md)、[Anima](references/anima-reverse.md)、[Krea2 / Moss](references/krea2-moss-reverse.md) 的目标语法和正式示例 |
| [data/](data/) | 轻量标签表、活动别名及[版本来源](data/il_sources.md) |
| [scripts/](scripts/) | [装配](scripts/build_dist.py)、[离线校验](scripts/validate_repo.py)、[元数据清洗](scripts/source_metadata.py)及[文字回归](scripts/validation_cases.py) |
| [dist/](dist/) | 三份目标专版和独立 Mode 3 粘贴版，由维护源生成 |
| [.github/workflows/validate.yml](.github/workflows/validate.yml) | PR 与主分支的离线检查 |

维护时编辑具名源码片段。正式英文示例在源码的 `text` 围栏前用 `<!-- example {"id":"…","target":"…","triggers":[]} -->` 声明所属目标和精确授权触发词；完整训练输入用独立 `input` 围栏。重建后，网页成品只保留用于执行的内容。导入自己的全量 UTF-8 CSV 时可运行：

```bash
python -B scripts/validate_repo.py --tags ../tag-snapshots/danbooru_tags.csv --aliases ../tag-snapshots/tag_aliases.csv
```

上例的 `tag-snapshots` 位于项目目录之外。显式传入的外部 UTF-8 CSV 可使用 BOM 或 CRLF，随仓表始终执行无 BOM、LF 校验。`--aliases` 可选。主表需要 `name,category,is_deprecated,post_count`，别名表需要 `antecedent_name,consequent_name,status`。随仓轻量表覆盖发布示例和纠偏材料，网页 IL 短表之外的词仍需可靠的在用记录。示例和回归采用人工约定的可见事实。

## 授权

原创项目使用 [MIT 许可证](LICENSE)，版权主体为 Lulu_Asuka。第三方标签数据的版本、提取范围和上游使用说明见[词表来源](data/il_sources.md)。
