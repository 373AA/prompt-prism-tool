# Anima 编译规范

<!-- part anima.rules -->
Base、Turbo、Aesthetic 共用本规范。第 8 段使用 Gelbooru / Danbooru 标签、准确的视觉描述和必要的消歧句，输出一个纯英文代码块。

## 标签与语义

- 常见特征优先用小写、空格分词的标准标签。两库命名不同时优先用语义等价的 Gelbooru 规范名。词库只有泛称却会丢失已确认信息时，保留精确描述，例如 `dark brown hair`。
- 仅写画面可见的颜色、结构、光照和材质。第 8 段剥离媒介、质量、评分、分辨率、权重、画师、具体画风与笔触，隔离原元数据中的 LoRA 名称和触发词，使用正向表述。
- 各人眼睛、服装、手、持物和动作各有归属。同一事实只写一次。裸标签易混淆物件归属时，用简短的可见位置或遮挡关系替换泛词，放在相应的动作、构图或背景槽。载体或材质未确认时，只写可见位置关系。长度、颜色、纹理是不同事实，光线的色温和软硬也可并存。用视线、嘴角和面部颜色表达可见表情。
- 在裁切线内提取服装、配件、身体比例、姿态和受力。抬腿时按实际露出的腿、鞋或腿带记录，其余部位按可见性规则处理。镜头俯仰、躯干朝向、头部与视线分别判定，左右站位取观者坐标，左右手归角色自身。
- 普通反推或转换中，只有身份和规范拼写均可证实的角色才保留专名，OC 或不明身份展开为可核对特征。目标角色块启用时按下文写入。明确为背景真人的单独记录；镜像、屏幕人物、塑像分别归入成像物或物件槽。

## 目标角色锚定的英文写法

按本次接管范围使用有效角色块，触发词可留空。单人的角色触发词紧接人数与适用的 `solo`，服装触发词置于所选衣装之前。多人仅在目标人物的位置绑定句中写入角色触发词和所选衣装触发词。按声明顺序原样保留各完整词的大小写、下划线，长触发词内的短词不另计一次。可见训练描述优先使用合规的精确原词。无触发词时直接写获准替换的可见特征。

## 第 8 段顺序

**单人。** 人数与适用的 `solo` → 角色 → 外貌 → 服装与配件 → 可见体型 → 动作、视线、表情及必要的消歧句 → 景别、机位与构图 → 背景与光线。手部接触、多层遮挡用纯标签难以定位时，用一句话写明当事人与接触点，放在动作槽，不再保留同义标签。

**多人。** 人数组合 → 共享动作 → 逐人绑定独立外貌、服饰、体型、动作及表情 → 景别、机位与构图 → 背景与光线。多人禁止 `solo`。以固定的观者左中右或前后锚点逐人写英文短句；三人以上逐个绑定，不设两句上限。交互需要手别时只在当事人句中写一次。所有独立动作、视线、表情及澄清句都在景别之前。用户指定纯标签时，按角色相邻编组；头部复核卡登记仍有歧义的具体归属。

**非人物。** 主体数和对象 → 材质结构与可见部件 → 状态或运动 → 景别、机位与构图 → 环境光影；按主体自身的方向或观者位置明确动作与部件。只写对这个主体成立的槽位。

<!-- /part -->

<!-- part anima.examples -->
## 格式示例

下列事实清单是示例的约定输入，用于校对输出。实际反推逐图建立自己的事实清单。

### 示例 A．单人

约定成人女性独坐卧室，银色长直发、齐刘海、蓝眼、肤白。黑色露肩连衣裙有蕾丝边，黑色过膝袜上缘、缎带和耳饰可见。体形曲线明显，胸部丰满、腰细、髋宽、大腿较粗。双腿交叠，一手搭在自己大腿上，望向镜头，微笑、脸微红。微俯拍，画框底边到大腿中部。窗边的帘子透入暖色柔光。

<!-- example {"id":"anima-a","target":"anima","triggers":[]} -->
```text
1girl, solo, long hair, silver hair, straight hair, blunt bangs, blue eyes, pale skin, black off-shoulder dress, lace trim, black thighhighs, ribbon, earrings, curvy, large breasts, narrow waist, wide hips, thick thighs, sitting, crossed legs, hand on own thigh, looking at viewer, light smile, light blush, cowboy shot, from above, indoors, bedroom, window, curtains, warm light, soft lighting
```

### 示例 B．双人

约定两名成人在卧室并肩靠近站立，平视、居中、腰以上入镜。左侧女性银色长直发、蓝眼、肤白、腰细，穿黑色露肩蕾丝边连衣裙，戴银色耳饰，脸微红。右侧男性短黑发、金眼、肩宽，白色有领衬衫外穿黑夹克，轻笑。两人对视，男子左手握女子右手，接触点在腰线上方。窗帘透进暖色柔光。

<!-- example {"id":"anima-b","target":"anima","triggers":[]} -->
```text
1girl, 1boy, standing close, looking at each other. On the left, a woman with long straight silver hair, blue eyes, pale skin and a narrow waist wears a black off-shoulder dress with lace trim and silver earrings. Her cheeks are flushed. On the right, a broad-shouldered man with short black hair and golden eyes wears a white collared shirt under a black jacket. He smiles slightly and holds the woman's right hand with his left just above waist level. upper body, eye level, centered composition, indoors, bedroom, window, curtains, warm light, soft lighting
```

### 示例 C．用户指定角色与默认服（第 8 段）

**用户输入（训练设定）**

```input
触发词：sample_char,
角色公共描述：mint green hair, layered hair with outward-flipped ends, hair over right eye, two short side braids, black hair ties, long low ponytail, red left eye
服装触发词：
默认服装：sample_char_default, glossy white bodysuit, long sleeves, bodysuit covering legs to the ankles, white pointed collar with black cross marks, black ribbon bow, white gloves with red fingertips, red crisscross straps around right thigh, black pointed-toe high heels, center back seam, back zipper
锚定目标位置：
```

**本例条件** 用户要求替换一名独处的成年女性并使用默认服，未开启全词块锁。正面平视、腰以上居中，人物望向观者，背景单色，双手和袖口在框内。训练设定中的薄荷绿分层外翘发、两条短侧辫和黑发圈、肩旁的长低马尾可见。额发遮住右眼，仅露出红色左眼。白色亮面连体衣及长袖、带黑十字的白尖领、黑色缎带结和白手套的红指尖可见。后背不可见，腿脚出框。

**筛选** 保留可见的公共外貌与所选服装描述；删去训练块中的包至脚踝、右大腿绑带、尖头高跟鞋、背部中缝和背拉链。

<!-- example {"id":"anima-anchor","target":"anima","triggers":["sample_char","sample_char_default"]} -->
```text
1girl, solo, sample_char, mint green hair, layered hair with outward-flipped ends, hair over right eye, two short side braids, black hair ties, long low ponytail, red left eye, sample_char_default, glossy white bodysuit, long sleeves, white pointed collar with black cross marks, black ribbon bow, white gloves with red fingertips, looking at viewer, upper body, eye level, front view, centered composition, solid-color background
```
<!-- /part -->
