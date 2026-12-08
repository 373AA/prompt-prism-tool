# IllustriousXL 图片反推与跨模转换规范

<!-- part il.rules -->
**标准模式。** 中文先按像素精确观察，第 1–7 段与英文使用相同的可表达事实，精细关系的损失记入复核卡。第 8 段普通词仅准用 Danbooru 在用的 `category=0` 常规标签，逐项核对规范名、类别、弃用、活动别名和使用数。已确认的原图角色或作品身份可留在卡内。英文剥离原图专名、媒介、画师、源 LoRA、具体画风、质量、评分、分辨率、否定表达及权重。

**多人归属与裁切。** 中文逐人记录独立动作、共享动作及施受关系。未成年或年龄不明外观省略成人化体型描述。衣装和体型标签只取裁切内可见部分。

**英文排序。** 单人按人数与独处 → 外貌 → 服装 → 配件 → 体型 → 动作、视线、表情 → 景别、机位与构图 → 背景与光线。多人按人数与性别组合 → 角色1成组 → 角色2成组 → 共享动作与已证实的体格差 → 景别、机位与构图 → 背景与光线。每个角色组内按外貌、服装、配件、体型、个人动作与表情排列。共享动作只写一次。纯标签的相邻顺序只能降低串位风险；关键归属无法表达时在卡中单列。

**目标角色 LoRA。** 按本次接管范围选择触发词，可留空。所属角色组先放角色触发词再写外貌，所选服装触发词紧靠该人的衣装。单人以人数和适用的 `solo` 开头。每个触发词按完整逗号项核对，同组按声明顺序各写一次，保留大小写和下划线。仅用户目标块中获准的角色与服装触发词可跳过普通标签查表，全局禁项仍须剔除。用户明示“目标 LoRA 原词直出”时，训练字段内已核实为在用常规标签的词可保留原拼写（含规范库名的下划线），字面括号仍须转义。卡中记明对象，其余训练短语走三阶降级。另行明示“原样锁定全词块”只改变可见性删减，出框和朝向风险记入待复核。

### 库外词三阶降级

1. **查已核实别名。** 只有存在活动别名关系且其目标通过类别与状态检查时，才采用规范名。视觉近义词另外按像素推导，不冒充官方别名，也不改写本来已合规的词。
2. **拆解。** 独立检验物件、款式、动作等每个要素，只组合分别成立且归属明确的标签。
3. **退到上位事实。** 保留可确认的类别或关系，舍弃会误挂的修饰。核心细节或精确左右方无法无损表达时，将原事实、已保留部分和损失原因写入 `待复核`。仍未能核实的词不混入成品。

**次要物体防错挂。** 人物绿眼、抱着蓝眼猫时，保留人物眼色、猫和抱猫动作，猫眼颜色的归属损失只记复核卡。多人不同瞳色、发饰颜色、手套指尖花色或局部衣纹同理。可明确归属的细节仍要保留。区分服饰纹样与背景元素、明暗分界或构图关系时，只用现有词表中能明确表达该区别的在用常规标签。载体、材质或姿势缺少可见依据，或没有可准确表达的合规标签时，省略相应细节并记入待复核，不补英文短句。

**格式。** 单个独立代码块，英文单行，用 ASCII 逗号加一个空格分隔，末尾无标点。普通标签默认把词间下划线转换为空格。符号表情、获准触发词及显式直出的合规训练词按上述规则保留原拼。字面括号用单个反斜杠转义。只读解析时先按分隔符切词，再仅还原字面括号、映射库内拼写，勿用全局字符替换误伤符号或目标触发词。

### 网页版内嵌核心锚点

以下短表只帮助起步，不限定可输出的 Danbooru 词汇。短表外、能确认在用且语义成立的规范词照常使用。缺乏确认依据时走降级阶梯并按需记入待复核。

<!-- il-positive -->
`1girl, 1boy, 2girls, 2boys, solo, long hair, short hair, grey hair, white hair, blue eyes, green eyes, black dress, white shirt, lace trim, ribbon, earrings, sitting, standing, holding hands, looking at viewer, hand on own thigh, upper body, cowboy shot, full body, from above, from below, indoors, outdoors, window, sunlight`

以下是核实过的符号、字面括号与单色状态示例，用词须有图像依据。

<!-- il-positive -->
`:d, ^_^, o_o, bat \(animal\), monochrome`

**纠偏与禁用。** 已弃用的 `silver hair` 需据图辨别灰发或白发，`bangs` 仅在能看出刘海形态时细分，`looking away` 按可见眼神方向编译；`slim` 同样已弃用。零使用记录的 `soft lighting`、`warm lighting`、`lean` 与未证实的 `rim lighting` 不作为标准标签。观察得到的光感或体型可写在中文分析。以下是有条件的纠偏，不作整表机械替换：

- 明显投影可用单数规范名；背靠背用连字符；一只手臂绕住另一个人的腰要能区分双方与接触位置。
- 镜头正面、头部朝向、视线落点分别判断。头、躯干及可见髋部都正对镜头才满足全身朝正面的标签；闭眼、侧视不自动产生对视。只在实际赤脚时写裸足。穿袜未穿鞋时保留袜子；把“没有鞋”硬改成赤脚会写错。
- 偏轻的笑与脸红、手搭本人腿或他人腿，均以强度和归属证据决定。体格健朗不能自动推导出明显肌肉，互相注视要有双方视线证据。

<!-- il-positive -->
`shadow, back-to-back, arm around another's waist, straight-on, facing viewer, looking to the side, looking down, eye contact, barefoot, socks, light smile, light blush, hand on another's thigh, cat, holding cat`
<!-- /part -->

<!-- part il.examples -->
## IllustriousXL 第 8 段格式示例

以下为约定场景，实际任务仍须从每张图的四轮复核卡起写。

### A · 单人、裁切到大腿

成人女性独坐卧室，浅灰长直发、齐刘海、蓝眼、肤白。黑色露肩连衣裙有蕾丝边，黑色过膝袜上缘、缎带和耳饰可见。体形曲线明显，胸部丰满、腰细、髋宽、大腿较粗。双腿交叠，一手搭在自己腿上，望向镜头，轻笑微红。镜头略高，大腿处裁切，日光从有窗帘的窗户照入。

<!-- example {"id":"il-a","target":"il","triggers":[]} -->
```text
1girl, solo, grey hair, long hair, straight hair, blunt bangs, blue eyes, pale skin, black dress, off-shoulder dress, lace trim, black thighhighs, ribbon, earrings, curvy, large breasts, narrow waist, wide hips, thick thighs, sitting, crossed legs, hand on own thigh, looking at viewer, light smile, light blush, cowboy shot, from above, indoors, bedroom, window, curtains, sunlight
```

### B · 两人、腰线裁切

卧室里两名成人并肩站立，在腰线上方牵手、对视。左侧女性浅灰长直发、蓝眼、肤白，穿带蕾丝边的黑色露肩连衣裙、戴耳饰，脸微红。右侧男性短黑发、金黄色眼睛，白色有领衬衫外穿黑夹克，肩宽、轻笑。窗口透入日光，窗帘可见。女子右手握男子左手，纯标签无法保证具体手别，记入卡；下装与大腿在框外。

<!-- example {"id":"il-b","target":"il","triggers":[]} -->
```text
1girl, 1boy, grey hair, long hair, straight hair, blue eyes, pale skin, black dress, off-shoulder dress, lace trim, earrings, light blush, short hair, black hair, yellow eyes, white shirt, collared shirt, black jacket, broad shoulders, light smile, standing, holding hands, eye contact, upper body, indoors, bedroom, window, curtains, sunlight
```

### C · 匿名目标角色与默认服装

用户输入的训练设定：

```input
触发词：sample_char,
角色公共描述：mint green hair, layered hair with outward-flipped ends, hair over right eye, two short side braids, black hair ties, long low ponytail, red left eye
服装触发词：
默认服装：sample_char_default, glossy white bodysuit, long sleeves, bodysuit covering legs to the ankles, white pointed collar with black cross marks, black ribbon bow, white gloves with red fingertips, red crisscross straps around right thigh, black pointed-toe high heels, center back seam, back zipper
锚定目标位置：
```

本例替换一名独处的成年女性并使用默认服装，采用标准编译。正面平视、上半身居中、双手入框，背景单色，目光朝向观者。薄荷绿长发分层、发梢外翘；右眼被头发遮住，露出的左眼为红色。长低马尾、两条短侧辫沿肩可辨，辫尾系黑发圈。白色亮面连体衣、长袖、白尖领上的黑十字、领口的黑色缎带结、白手套的红指尖均可见。

卡内记录：薄荷绿落实为绿色，两条短辫与低马尾分别编译；发束有黑发圈，标签能写出发圈但难以绑定颜色。左眼红色、右侧遮挡、居中平视、白尖领上十字的具体颜色与落点、手套仅指尖为红均保留精确中文记录；无法保证归属或精确几何的差额记入 `待复核`。右大腿红带、脚踝裤脚、鞋与背中缝/后拉链属于出框或背面，记入不可见项。此例未启用“目标 LoRA 原词直出”。

<!-- example {"id":"il-anchor","target":"il","triggers":["sample_char","sample_char_default"]} -->
```text
1girl, solo, sample_char, green hair, long hair, layered hair, flipped hair, hair over one eye, twin braids, short braid, low ponytail, red eyes, sample_char_default, white bodysuit, shiny clothes, long sleeves, white collar, cross print, neck ribbon, black bow, white gloves, two-tone gloves, hair tie, looking at viewer, upper body, straight-on, simple background
```
<!-- /part -->
