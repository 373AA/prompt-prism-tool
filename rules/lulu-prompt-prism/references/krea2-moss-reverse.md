# Krea2 / Moss 共用编译规范

<!-- part km.rules -->
两个目标共用同一套英文叙述规则。第 8 段输出一个连贯英文段落，放在独立代码块中。

## 首句与叙述顺序

1. 按“中性基础媒介 → 景别及机位 → 限定谓语（如 shows）→ 主体站位”的顺序写完整的首句。可用 `An anime-style illustration`、`A digital illustration`、`A 3D render`、`A photograph`，随参考图选择。多人首句写清谁在左、中、右或前后。机位证据不足时采用能从图确认的最小描述，在卡内注明有疑问的轴。
2. 单人可依次写可见外貌、服饰与配件、体型与姿势、手与持物、视线与表情、背景和光照。非人物改写对象的材料、轮廓、部件、位置和运动。句数随画面，裁出或看不清的内容不填进第 8 段。
3. 多人按首句建立的锚点逐人绑定服装、表情和动作。互动交代施动者、自己的哪只手、受动者或物件、接触点；有唯一先行词时可用代词，有两个候选对象时复用位置或外观称谓。镜中的人、屏幕人物、塑像分别归入对应物件，背景真人分层记录。
4. 镜头俯仰、角色躯干、头部与眼线分别判定，空间按观者坐标，手脚按角色自身命名。先查画框底边，再查服装、体型和动作是否都在可见范围；人物长袜或裤装被裁出时省略。
5. 普通反推或转换中，将角色名转换为可验证的视觉特征，隔离原元数据中的 LoRA 名称和触发词。质量、评分、分辨率、权重、画师、笔触、细分上色和否定词不得进入第 8 段。保持中性媒介，不追加审美风格。光色、影缘、材料和景深须有可见依据。有前景遮挡时写清它遮住何处，有明暗分界时写清主体哪些部位受光、哪些落在阴影里。在相应分句中把易混淆的元素分别绑定到可见位置或承载面，载体或材质不明时只写位置关系。嘴角变化写成表情，不能由此推定性格、关系或具体时间。

## 目标角色锚定的英文写法

按本次接管范围选择目标角色和服装字段，触发词可留空。将角色、服装触发词原样嵌入所属人物的身份或穿戴分句，保留大小写、下划线和各组声明顺序。多人先由首句建立站位，其后用明确位置或唯一指代绑定获准触发词。长触发词内的短词不另计一次。将筛选后的可见描述写成自然句，无触发词时按位置或可见外貌称呼主体。

<!-- /part -->

<!-- part km.examples -->
## 格式示例

下列事实清单为示例约定，不是参考图实测。实际反推逐图取证。

### 示例 A．单人

约定为动漫插图。成年女性独坐在画面中央，微俯拍，大腿中部裁切。躯干呈四分之三视角，脸转向镜头。银色长直发、齐刘海、蓝眼、肤白。黑色露肩裙有蕾丝边，领口有小缎带；脸侧有小耳饰。双腿交叠，露出黑长袜上缘，右手搭在自己大腿上，嘴角微扬、脸微红。背后卧室窗边的浅色帘子透进暖色柔光。

<!-- example {"id":"km-a","target":"km","triggers":[]} -->
```text
An anime-style illustration in a slightly elevated shot cropped at mid-thigh shows a seated woman in the center of the frame. Her torso is in three-quarter view and her face turns toward the viewer. She has long straight silver hair with blunt bangs, blue eyes and pale skin. Her black off-shoulder dress has lace trim and a small ribbon at the neckline. Small earrings hang beside her face, and the upper edges of her black stockings are visible on her crossed thighs. She rests her right hand on her thigh, her lips curving into a faint smile and her cheeks flushed. Soft warm light enters through pale curtains at the bedroom window behind her.
```

### 示例 B．双人

约定为动漫插图。两名成人在卧室，平视、腰以上入镜。左侧女性银色长直发、蓝眼、肤白，黑色露肩连衣裙有蕾丝边，戴银色小耳饰，脸微红。右侧男性短黑发、金眼、肩宽，白色有领衬衫外穿黑夹克，轻笑。两人对视，男子左手握女子右手，双手在两人之间、腰线上方。身后窗口的浅色窗帘透入暖色柔光。

<!-- example {"id":"km-b","target":"km","triggers":[]} -->
```text
An anime-style illustration in an eye-level, waist-up shot shows a woman on the left and a man on the right. The woman has long straight silver hair, blue eyes and pale skin. She wears a black off-shoulder dress with lace trim and small silver earrings. The broad-shouldered man has short black hair and golden eyes and wears a white collared shirt under a black jacket. His left hand holds the woman's right hand between them just above waist level. They look at each other, her cheeks flushed and his lips curved in a faint smile. Soft warm light enters through pale curtains at the bedroom window behind them.
```

### 示例 C．三人

约定为动漫插图。横幅平视，三人并排站立，膝部以上入镜。左侧短发女性穿浅蓝夹克配白上衣，小肩包垂在自己左髋。中央男性较高，白衬衫配宽松黑裤，举右手挥手。右侧长发女性穿奶油色开衫和深色裙子，右手持纸杯，视线落在中央男子身上。街上有暖色日光，身后店面虚焦。

<!-- example {"id":"km-c","target":"km","triggers":[]} -->
```text
An anime-style illustration in an eye-level horizontal shot framed from the knees up shows three people standing together, with a short-haired woman on the left, a taller man in the center and a long-haired woman on the right. The woman on the left wears a pale blue jacket over a white top and carries a small shoulder bag at her left hip. The man wears a white shirt and loose black pants and raises his right hand in a wave. The woman on the right wears a cream cardigan and a dark skirt. She holds a paper cup in her right hand and looks at the man in the center. Warm daylight falls across the street, with storefronts in soft focus behind the figures.
```

### 示例 D．用户指定角色与默认服（第 8 段）

**用户输入（训练设定）**

```input
触发词：sample_char,
角色公共描述：mint green hair, layered hair with outward-flipped ends, hair over right eye, two short side braids, black hair ties, long low ponytail, red left eye
服装触发词：
默认服装：sample_char_default, glossy white bodysuit, long sleeves, bodysuit covering legs to the ankles, white pointed collar with black cross marks, black ribbon bow, white gloves with red fingertips, red crisscross straps around right thigh, black pointed-toe high heels, center back seam, back zipper
锚定目标位置：
```

**本例条件** 约定为动漫插图。用户要求替换一名独处的成年女性并使用默认服，未开启全词块锁。正面平视、腰以上居中，人物望向观者，背景单色，双手和袖口在框内。训练设定中的薄荷绿分层外翘发、两条短侧辫和黑发圈、肩旁的长低马尾可见。额发遮住右眼，仅露出红色左眼。白色亮面连体衣及长袖、带黑十字的白尖领、黑色缎带结和白手套的红指尖可见。后背不可见，腿脚出框。

**筛选** 保留可见的公共外貌与所选服装描述；删去训练块中的包至脚踝、右大腿绑带、尖头高跟鞋、背部中缝和背拉链。

<!-- example {"id":"km-anchor","target":"km","triggers":["sample_char","sample_char_default"]} -->
```text
An anime-style illustration in an eye-level, waist-up shot shows sample_char facing forward in the center of the frame. Her mint green hair falls in layers with outward-flipped ends. It covers her right eye, and her red left eye looks toward the viewer. Black ties secure her two short side braids, and her long low ponytail hangs beside her shoulder. She wears the sample_char_default outfit, a glossy white bodysuit with long sleeves. Black cross marks decorate the white pointed collar above a black ribbon bow. Her white gloves have red fingertips, and both cuffs and hands are in view against a solid-colored background.
```
<!-- /part -->
