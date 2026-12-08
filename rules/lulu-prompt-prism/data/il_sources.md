# IL 标签校验数据

`il_tags.csv` 仅收录本仓库示例、核心提示与已核对的纠偏词。用于离线校验仓库发布的英文范例。网页版可使用短表外已可靠核实的规范词。维护者要发布含新词的标准示例时，先补充对应快照记录。

项目的 MIT 许可仅适用于项目原创部分。上游数据库、词表及采集快照依其各自条款使用，本项目不授予其额外权利。参见 [Danbooru 使用条款](https://safebooru.donmai.us/terms_of_service) 及下列来源的发布说明。

## 数据来源

- 主表从 [Hanatsumi 导出的 Danbooru tags.csv](https://huggingface.co/datasets/licyk/danbooru_tags/blob/f2682a6c44ceca78b5e8f149b440cf3eb488dc76/danbooru_tags.csv) 逐词提取。固定提交为 `f2682a6c44ceca78b5e8f149b440cf3eb488dc76`，[完成记录](https://huggingface.co/datasets/licyk/danbooru_tags/blob/f2682a6c44ceca78b5e8f149b440cf3eb488dc76/danbooru_tags.state.json) 为 2026-10-02 UTC、1,836,939 条。原始 CSV 的 SHA-256 为 `170650c2c485499ee86cd5ab04a76672f88c7452a71ec65273acb50421f76507`。
- 正向示例与基础词另用 [2026-11-23 使用计数快照](https://huggingface.co/datasets/HDiffusion/historical-danbooru-tag-counts/blob/df3f388acf72fd75eb922a799108791a0f79e4e5/danbooru-2026-11-23.csv) 复核规范名及使用记录。该文件 SHA-256 为 `da099b62ceceb5a73b12b3de12117d1b57a1991f45ab1732625b526c0fc24218`。计数快照不提供弃用状态；表内计数与弃用字段统一取主表日期。
- `il_aliases.csv` 仅收录经 Danbooru 官方目标条目确认的活动别名。核验入口为 [grey hair](https://safebooru.donmai.us/wiki_pages/grey_hair)、[straight-on](https://shima.donmai.us/wiki_pages/straight-on)、[shadow](https://shima.donmai.us/wiki_pages/shadow) 与 [bow (weapon)](https://safebooru.donmai.us/wiki_pages/bow_%28weapon%29)。正式名称替换、视觉概念纠偏、自然语言翻译分别处理。

## 读取约定

主表四列是 Danbooru 原始拼写 `name`、类别 `category`、布尔值 `is_deprecated` 和快照时点的 `post_count`。常规输出将多词标签以空格展示。显式直出时，用户训练字段中的原库名同样逐项查表，合规后可保留词间下划线；比对时使用原始库名，表情中的下划线始终保留，字面括号还原后再查表。校验需同时检查类别 0、未弃用、有用例、非活动别名源，以及项目禁用内容。质量词、细分画风和否定词还受项目全局禁令限制，无论其上游类别为何。别名表的目标还须通过同一准入检查。[Danbooru 标签 API 字段定义](https://safebooru.donmai.us/wiki_pages/api%3Atags)

纠偏记录允许为零计数、已弃用、非 0 类别或与项目规则冲突，便于指出准确原因。比如零使用的条目与“查无此词”是不同状态。已弃用的 [silver hair](https://shima.donmai.us/wiki_pages/silver_hair)、[bangs](https://safebooru.donmai.us/wiki_pages/bangs) 和 [looking away](https://shima.donmai.us/wiki_pages/looking_away) 需按原图重判。[no shoes](https://safebooru.donmai.us/wiki_pages/no_shoes?z=1) 表示穿袜类但未穿鞋，不能直接编译成赤脚。

更新数据时固定上游版本和校验和，按旧表和新增样例的词名重新提取，再复查活动别名、项目禁词和所有产物。快照是词表证据，单张图的可见性和实际模型还原效果需要分别核对。
