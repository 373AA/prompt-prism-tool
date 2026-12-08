# LuLu 棱镜工作台

**v1.1** · 2026-12-09 · [更新记录](#更新记录)

> **上游项目**：[Lulu Prompt Prism · 图片反推神器 / Image-to-Prompt](https://civitai.red/models/3075151/lulu-lulu-prompt-prism-image-to-prompt)（Civitai，作者 Lulu_Asuka）。本仓库是在它那套提示词规则的基础上做的 Web 工作台——把「手动贴模板 + 对话」变成三模式 × 四底模、带前置标签反推和本地 / API 双通道的可运行界面。规则原文在 `rules/lulu-prompt-prism/`，来源说明见[文末](#来源与致谢)。

把一张（或一对）参考图，按 **lulu-prompt-prism** 那套规则反推成目标底模能吃的英文正向提示词。三个模式、四个底模，本地模型和云端 API 随便切。

v1.1 起多了**第三条通道「纯反推」**：整条链路里没有大模型，只跑 tagger 出 booru 标签串，2-4 秒一次、不占显存；角色那一段本地认不出来时，再问一次豆包（火山方舟）的视觉接口把角色名补上。见[纯反推](#纯反推不接大模型)。

![界面](docs/ui.png)

> 模型和 llama-server 不进仓库（几个 GB），照下面的[下载清单](#下载清单)自己拿，都是公开来源。规则库在 `rules/lulu-prompt-prism/`。

```
参考图 ─┬─ 标签反推（可选，前置）─┬─ 四轮视觉复核 ─┬─ 1-7 段中文事实清单
        │                          │                └─ 第 8 段英文提示词（一键复制）
        └─ 原始提示词 / 上一轮英文（可选）

纯反推（v1.1，第三通道，不接大模型）：参考图 ─ tagger ─ booru 标签串
                                              └─ 角色空/低分 ─ 豆包视觉接口 ─ 角色名
```

## 准备环境

```
git clone https://github.com/373AA/prompt-prism-tool.git
cd prompt-prism-tool
```

**Python 3.10 或更新**，然后装四个依赖：

```
pip install -r requirements.txt
```

只有 `onnxruntime` `numpy` `pillow` `requests`，没有 torch，装起来很快。

### 下载清单

下面每一项都是公开来源。**模型本体不随仓库分发**，一是体积，二是各家许可证不一样——不过现在不用手工搬了，向导里点按钮就下，这张表留作手动备份和来源核对。

| 用途 | 下什么 | 在哪 | 注意事项 |
|---|---|---|---|
| 出提示词 · 必需 | `QwenPaw-Flash-9B-heretic-MTP` 的 `Q6_K` + 同仓库的 `mmproj-*.gguf` | [daydreamwarrior/QwenPaw-Flash-9B-heretic-MTP-GGUF](https://huggingface.co/daydreamwarrior/QwenPaw-Flash-9B-heretic-MTP-GGUF) | **mmproj 必须一起下**，少了读不了图，只会在报错里提一句 `image input is not supported`。16G 显存实测占 11.75 GB |
| 推理后端 · 必需 | `llama-server.exe` + 同包 dll | [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) | N 卡挑 `win-cuda-x64-*` 那个 zip，解压即用，不用自己编译。CUDA 运行库在包里，不用另装 |
| 反推模型 · A | `model.onnx` + `selected_tags.csv` | [SmilingWolf/wd-eva02-large-tagger-v3](https://huggingface.co/SmilingWolf/wd-eva02-large-tagger-v3) | 1.26 GB + 308 kB。两个文件都改成 `wd-eva02-large-tagger-v3.onnx` / `.csv`，放在同一目录 |
| 反推模型 · B | `model.onnx` + 配套的 tags csv | [deepghs/pixai-tagger-v0.9-onnx](https://huggingface.co/deepghs/pixai-tagger-v0.9-onnx) | 1.2 GB。同样改名成 `pixai-tagger-v0.9.onnx` / `.csv` |

HuggingFace 直连慢的话，域名换成 `hf-mirror.com` 一般能跑满带宽；ModelScope（魔搭）上这两个 tagger 也有同名镜像。

反推模型那两个是**可选**的——不放也能用，只是少一层「先把图翻成 booru 标签」的前置召回。上面第 1、2 项是跑通的最小集合。

放好之后：

- `.gguf` 和 `mmproj` 丢进 `model_roots` 指的目录，面板点「重扫」就能看到
- `.onnx` + 同名 `.csv` 丢进 `taggers\`，或者改 `core/tagger.py` 顶部的 `DEFAULT_SOURCES` 指到你已有的目录

## 启动

### 启动器（推荐，不用装 Python）

双击 `LuLu启动器.exe`。窗口一开就自动起服务并打开页面，左边绿点表示在跑。

- **检查更新 / 立即更新**：拉 GitHub 上的最新提交。目录里是 git 仓库就走 `git pull --ff-only`，没有 git 就下分支 zip 覆盖
- **改端口**：状态栏右侧填端口，回车或点「应用」即写进 `config.json` 并按新端口重启；配置的端口被别的程序占住时，启动器自动往后找空端口并在日志里说明
- 覆盖只动代码：`config.json`、`models\`、`taggers\`、`bin\`、`logs\`、`runtime\` 一律跳过
- 本地有未提交的改动时不会闷头覆盖，先问一次；改过的文件备份到 `backup\<时间戳>\` 再对齐远端
- 更新完自动重启服务，窗口不用关

exe 里带了 Python 运行时和 onnxruntime，目标机器不用另装 Python。exe 本身只是个薄壳（`entry.py`），找到同目录的 `launcher.py` 就跑它——界面代码在磁盘上，和 `updater.py` 一样随更新覆盖，**改界面不用重新打包**。只有引导层 `entry.py` 变了才需要重打。

不想自己打 exe 的话，直接下 [Releases](https://github.com/373AA/prompt-prism-tool/releases/latest) 里的 `LuLu-Prism-Launcher-v1.1.zip`（55 MB，含 exe、运行时和源码，解压双击即用）。exe 与 `_launcher\` 共 138 MB，不进仓库；要自己打就双击 `打包exe.bat`。

### 脚本 / 命令行

本机已经有 Python 环境时，双击 `启动.bat`，或者：

```
python server.py --port 8792 --no-browser
```

浏览器打开 <http://127.0.0.1:8792>。

### 首次启动向导

缺东西的时候第一次打开会盖一层全屏向导，挨个查五行：Python 依赖、llama-server、本地模型 + mmproj、反推权重、提示词规则库。绿色=已就绪，黄色/红色=缺，一行一项补完才能进主界面。

补法是分开的：

- 依赖三件套（numpy / onnxruntime / Pillow）点一下就 pip 直装，**只补缺的**，不动你环境里已有的版本
- llama-server 和模型动辄几百 MB 到几 GB，只列名称和体积，你点哪个下哪个；带进度条，支持 Range 的源能续传，中断了再点接着跑

下载源都做了双备份：HuggingFace 走 `hf-mirror` 优先、官方兜底；GitHub release 走直连、`gh-proxy` 兜底。另外**20 秒还跑不到 2 MB 的源会自动换下一个**。本机开着 Clash 之类的代理（探测 7897 / 7890 / 10809 / 1080）会自动接管——实测同一个 llama-server 包，直连 0.05 MB/s，走 `127.0.0.1:7897` 是 32 MB/s，差的不是一点。

不想看向导就点右上角状态栏那行「环境就绪 / 环境缺 N 项」，随时能再打开。检测逻辑全在后端 `/api/env`，命令行也能查：

```
curl http://127.0.0.1:8792/api/env          # 五项状态 + ready
curl http://127.0.0.1:8792/api/env/catalog  # 可下载清单（含是否已装）
```

## 标签反推（前置环节）

**没有原始提示词/元数据时，先用判别式 tagger 出一版标准 booru 标签，再交给大模型。** 这一步不依赖 ComfyUI，直接 `onnxruntime` 调权重，两三秒出结果。

UI 上在原词框上方是一整块：模型下拉、阈值、反推按钮，加三个互斥的跑法按钮（单模型 / 双模型·串联 / 双模型·并发），再下面是「原词留空时自动反推」和「只喂共识」两个开关。勾着自动的那条，直接点「开始反推」也会先跑一遍 tagger，不用手动点。

- 反推结果**会填进原词框但标成候选标签**，链路里以「判别式模型给出的候选 booru 标签，只当召回参考」的身份出现，明确要求逐条回图找证据、错的删、重复合并、`blurry`/`lowres`/`cover image` 一律不采纳。所以不会被当成真原词照抄。
- 填进去后你可以手动删改，改完再跑——这就是「先反推给人看，再交给 9B」的半自动用法。

### 纯反推（不接大模型）

顶部第三个通道「纯反推」，整条链路里没有大模型：图进去，booru 标签串出来，直接能粘进 WebUI。跑一次 2-4 秒，不占显存，也不用等模型加载。

![纯反推](docs/pure-tag.png)

上面这张就是实跑结果：PixAI v1.0 单模型 3.9 秒出 56 个标签，角色那一段本地自己认出了 `hatsune_miku`（0.955），没走到豆包。

两个模型并发时会把两边都认的标签排前面（白色 chip），只有一个模型认的标成灰色，鼠标悬停能看到是哪个模型、分数多少。角色标签单独用绿色区分类别。

**角色补全**：判别式模型有个天然短板——长尾角色它不认识，`character` 那一段经常空着或者给个低分糊弄。所以加了一层兜底：角色标签最高分低于阈值（默认 0.5，界面上可调）时，把图发给豆包的视觉接口问一次，认出角色就把它插到标签串最前面。`original` / `oc` 这类不算角色名（那是「没出自任何作品」的意思），会被跳过。

Key 在「模型与接口设置 → 豆包角色识别」里填一次就行，旁边有「试连」和「清除 key」。填的值写到工作台目录之外的本地凭据文件（`E:\doubaozhuangyong\.secrets\ark.txt`），不落 `config.json`，git 扫不到；也认环境变量 `ARK_API_KEY`，优先级最高。

模型默认 `doubao-seed-2-1-lite-260915`（能看图的便宜档，0.8 元/百万输入 tokens，每个模型自带 50 万免费额度），接口地址 `https://ark.cn-beijing.volces.com/api/v3`，两个都能在界面上改。

**注意**：光有 Key 还调不通，得先在火山方舟控制台「开通管理」里把要用的模型开通（不开通报 `has not activated the model`）。同一个地址和模型也能填到上面「API 地址 / API 模型名」那组，让主链路直接走豆包；那组的 Key 存在 `config.json`，而 `config.json` 本身在 `.gitignore` 里，不会上传。

没配 key 也能用「纯反推」，只是角色那一步跳过。

补进来的角色标签在「角色」卡片里标明来源（豆包补的 / 反推模型给的 / 没认出来）和置信度，不会和本地结果混在一起。

### 仅用大模型（跳过反推）

原词框上方那个「仅用大模型」按钮，一键把前置反推整段关掉：图直接从像素进视觉模型，走「一张图 → 八段中文解析 + 第 8 段英文提示词」的单段链路。打开后下面的模型下拉、阈值、跑法、两个开关会整体置灰不可点，原词框提示改成「纯大模型档可留空」。

配置存 `tagger.pure`，也可在 `/api/run` 里传 `"pure": true` 只对单次生效。跑完页面按钮下方提示「跳过标签反推，图直接交给视觉模型」，日志首行是「纯大模型：跳过标签反推」，结果里的 `tagger` 为 `null`。

代价是丢掉 tagger 那层长尾召回（`stuffed_rabbit` 这类小物件不如喂了标签稳），换来的是单次 28.3 s 跑完（有反推常见 39 s 上下）和零额外权重加载——只带 `.gguf` + `mmproj` 也能跑通。什么时候用它：手上这批图不追求最细的物件还原，或者干脆没装 `.onnx`。

现成模型（直接扫两个插件目录，`.onnx` + 同名 `.csv` 配对即认）：

| 模型 | 来源 | 预处理 | 默认阈值 | 实测（CPU，448×448） |
|---|---|---|---|---|
| `wd-eva02-large-tagger-v3` | WD14-Tagger | NHWC、RGB→BGR、白底、**不除 255** | gen 0.35 / char 0.85 | 2.9 s / 46 标签 |
| `pixai-tagger-v0.9` | Booru-Tagger | NCHW、灰底 128、`/255` + `(x-0.5)/0.5`、取第 3 个输出 | gen 0.30 / char 0.85 | 3.1 s / 53 标签 |
| `pixai-tagger-v1.0-448` | 自备（见下） | NCHW、黑底 0、BILINEAR、`(x-0.5)/0.5`、单输出 logits 走 sigmoid | gen 0.35 / char 0.27 | 3.6 s / 32 标签 |

**pixai v1.0** 是 2025 年 9 月放出来的新版，30877 个标签（v0.9 是 13461），把版权/IP、画风、meta 单独分了段，同一张图对服装版型、镜头角度的召回明显更细，还会自己纠正 v0.9 的错标（那张白发图 v1.0 给 `white_hair`，v0.9 给的是 `blonde_hair`）。它和 v0.9 判若两模型，所以代码按「输出数量」分流：只有一个输出就走 v1.0 分支（黑底 + sigmoid）。

权重不在 ComfyUI 插件里，要自己下，`taggers\` 下放三个文件：

```
taggers\pixai-tagger-v1.0-448.onnx        388 KB    ← fp32.onnx 改名
taggers\fp32.onnx.data                    1846 MB   ← 必须保持这个文件名
taggers\pixai-tagger-v1.0-448.csv         0.9 MB    ← 从 config.json 转的标签表
```

来源是 [HentaiSL/pixai-tagger-v1.0-onnx-1008-672-336-ft](https://huggingface.co/HentaiSL/pixai-tagger-v1.0-onnx-1008-672-336-ft) 的 `448-ft/onnx/`。**`.data` 千万别跟着 onnx 改名**——ONNX 内部记的外部权重路径写死是 `fp32.onnx.data`，改名就加载失败。csv 也不用自己造：只放 `fp32.onnx` + `config.json`（`448-ft/onnx/` 里的那个），启动时会按 `tags` / `tags_split` 现生成一份。

官方阈值给的是 gen 0.17，实测太松（80 条打满、一堆 0.2 分的噪音），0.35 是这条曲线的拐点，跟 WD14 一致，方便双模型对齐。

代码里也留了 `camie`（ImageNet 归一化、取第 2 个输出）和 `cl-tagger v1/v2`（SigLIP2 直缩 384）的分支，把对应权重和 metadata 放进这两个 `models\` 目录就会自动出现在下拉里。

> 用 CPU 跑是故意的：那 1.2 GB 模型搁显卡上要占 1.5 GB，跟 9B 的 11.75 GB 抢 16G 显存容易顶掉。CPU 两三秒，换来整条链路不会 OOM。

### 三种跑法：单模型 / 双模型串联 / 双模型并发

反推模型下拉框下面有三个按钮，互斥切换，配置存 `tagger.mode`：

| 跑法 | 行为 | 适用 |
|---|---|---|
| `single` | 只跑第一个下拉里选的那一个 | 追速度，或只信任某一个模型 |
| `serial` | 先跑第一个，再跑第二个，**模型常驻内存**，第二次起不用重载 | **默认推荐**，热跑 2.0 s，比并发还快 |
| `parallel` | 两个同时跑 | 只在第一次冷启动时和串联差不多，热跑反而慢 0.35 s |

第一个下拉在跑法下面再加一行「第二个」，只有双模型时才出现，样式和第一个一致，列出「模型名 · 体积」，系别信息在 option 的 title 里。**两个下拉任何时候都能改**——双模型只是多跑一个，不是把第一个锁死。选它的时候会写进 `tagger.model2`。几种边界都兜住了：

- 第二模型没选 → 自动挑一个跟主模型不同的
- 选成和主模型同一个 → 自动换另一个，不会重复跑两遍
- 选的权重文件已经被删了 → 同样自动兜底
- 手动换主模型、正好撞上第二模型 → 第二模型自动挪开

**两个模型各有各的阈值框。** 第一行是主模型的（`tagger.threshold`），第二个下拉右边那个是第二模型的（`tagger.threshold2`），默认填该模型自己的出厂阈值——`wd-eva02` 0.35、`pixai` 0.30——换模型时阈值框会跟着换成新模型的默认值。这样 WD14 可以继续 0.35 吃满召回，PixAI 单独拧到 0.55 只留硬证据，互不干扰。

实测（同一张图，WD14 固定 0.35，只动 PixAI 的阈值）：

| PixAI 阈值 | PixAI 标签 | 合并总数 | 共识 | 丢弃 |
|---|---|---|---|---|
| 0.30 | 53 | 57 | 42 | 15 |
| 0.35 | 48 | 52 | 42 | 10 |
| 0.55 | 34 | 49 | **31** | 18 |

阈值放到 0.55 后共识从 42 掉到 31，说明被砍掉的多是两家不一致的低分项——想收紧就调这里，比事后手工删标签省事。

三种跑法共用同一份 session 缓存（`_session()` 按权重路径缓存，不分线程桶），所以来回切换不用重新加载 1.2 GB 权重。

实测（同一张图，阈值 0.35）：

| 跑法 | 标签数 | 共识 | 冷启动 | 热跑 |
|---|---|---|---|---|
| 单模型 | 46 | — | 2.25 s | 1.0 s |
| **双模型串联** | **52** | **42** | **3.99 s** | **2.02 s** |
| 双模型并发 | 52 | 42 | 6.4 s | 2.37 s |

> 反直觉但有数据：CPU 上串联比并发快。两个 1.2 GB 模型并行会互抢内存带宽，1.0 + 1.2 s 的串行反而只需 2.0 s，并行的墙钟却要 2.37 s。**默认就用串联。**

### 只喂共识

勾上「只喂共识」，多模型结果里只有**两个模型都认**的那批进提示词，单模型才认的长尾不喂，但仍然会**完整返回**：

- 绿色胶囊 = 进了提示词的那批
- 灰色划线胶囊 = 被丢弃的那批（0.35 / 0.30 时 15 条，0.35 / 0.35 时 10 条），鼠标悬停能看是哪个模型认的、分数多少
- 丢掉的那批**不白丢**：胶囊区标题右边有「复制」，点一下把标签按 `a, b, c` 拼成一行进剪贴板，想挑回来再粘回原词框就行；走自动反推（不手动点「反推」）时，右侧提示词卡底部也会自己长出一块「本次丢弃 N 条」，同样带复制按钮，不用回头去左边找
- 原词框里只有共识块，不会把不要的塞给 9B

提示词也跟着换了一套措辞：告诉模型这些是双模型共识、置信较高但仍要回图确认归属，并补一句「单模型才认出的长尾已被剔除，若图上看到清单外的明显细节，直接按图像补写，不要因为清单里没有就不写」——防止它被剪短的清单带偏，把该有的细节也一起省了。

实测（串联 + 只喂共识，0.35 / 0.35）：反推 2.0 s 出 52 条、进 42 条、丢 10 条；全链路 Mode 2 共 **23.0 s**，比全喂的 31.5 s 快 8.5 s，八段齐全，第 8 段自己补了 `A-line skirt`、`bed edge` 这种清单里没有的细节。

同一份明细也走接口：`POST /api/run` 跑完，`GET /api/last` 的 `result.tagger.dropped_tags` 是字符串数组（原始下划线形式，如 `["window_shadow","hand_between_legs",...]`），`result.tagger.dropped` 是条数。脚本里想拿这 10 条做别的处理，直接读这个字段，不用去刮界面。

## 三个模式

| 模式 | 输入 | 用途 |
|---|---|---|
| **Mode 2 纯图** | 一张原图 | 从零反推。最常用 |
| **Mode 1 带原词** | 一张原图 + 原始提示词或生成元数据 | 跨模转换。能吃 WebUI/Forge 的 PNG Info、Civitai 的 Prompt 块、ComfyUI JSON、NovelAI 元数据，自动剥掉质量词、Steps、LoRA 哈希 |
| **Mode 3 Diff** | 图 1 原图 + 图 2 成品 + 上一轮完整英文 | 图出来差口气时局部改词，只动该动的槽位 |

三个模式在界面上就是顶部那排按钮，切过去左侧面板会跟着变（下面三张是同一套界面在三个模式下的样子）：

**Mode 2 纯图** —— 只有一个图槽，见页首那张主图。

![Mode 1 带原词](docs/mode1.png)

**Mode 1 带原词** —— 图槽下面多出原词框，直接粘 WebUI/Forge 的 PNG Info（含 `Steps / Sampler / CFG / Seed / Model / LoRA`），运行前会自动把步子、采样器、LoRA 哈希这些跟画面无关的字段剥掉。

![Mode 3 Diff](docs/mode3.png)

**Mode 3 Diff** —— 两个图槽（原图 + 成品），原词框换成「上一轮完整英文提示词」，按钮变成「生成差异修正」。

## 四个底模

顶部点一下就换，切换只影响 system 里加载哪份规范，不用重启：

- **Anima** — Gelbooru/Danbooru 标签流，单人顺序、多人逐人绑定
- **IllustriousXL** — Danbooru 标签流，带 `category=0` 原词直出与三阶查表降级
- **Krea2** — 连贯英文段落，不是标签
- **Moss** — 与 Krea2 共用同一套叙述规范

## 两条大模型通道

顶部那排按钮里，前两个走的是这两条通道；第三个「纯反推」不接大模型，单独一套面板，见[纯反推](#纯反推不接大模型)。

**本地模型**（默认）

自动扫描 `model_roots` 下的所有 gguf，并给每个模型配对同族的 `mmproj` 视觉投影文件。点「开始反推」才起 llama-server，跑完自动卸载，不占显存。勾「跑完不卸载」可以连跑多张。

实测（RTX 5080 16G，同一张单人图，Mode 2）：

| 模型 | 量化 | 显存 | 单次耗时 |
|---|---|---|---|
| QwenPaw-Flash-9B-heretic-MTP | Q6_K + mmproj | 11.75 GB | 19.6 s |
| Qwen3.8-27B | IQ3_S + mmproj | 15.3 GB | 26.8 s |

**API**

任意 OpenAI 兼容接口都行：官方、DeepSeek、通义、豆包、各种中转站。填三项：`base_url`、`key`、模型名。支持 `data:image/...` 视觉输入，点「试连」会发一条最小请求验证通不通。

![API 通道与接口设置](docs/api.png)

设置区打开就是上面这样：本地模型那组（扫描到的 gguf、mmproj、启动/卸载/重扫）和 API 那组（地址、Key、模型名、保存/试连）挨在一起，下面再接「豆包角色识别」那三项。截图里 Key 只显示「已保存（留空不改）」，不会回显明文。

> 这台机器直连 `api.openai.com` 会超时，用中转站或国内服务商的兼容端点更省事。

## 配置

首次启动会在根目录生成 `config.json`（已在 `.gitignore` 里，不会提交）。几个常用项：

```jsonc
{
  "skill_dir": "./rules/lulu-prompt-prism",                 // 规则目录，留空则用包内默认
  "llama_exe": "C:\\llama.cpp\\llama-server.exe",
  "model_roots": ["C:\\models\\gguf"],                      // 可多个
  "local": { "port": 8091, "ctx": 32768, "ngl": 99, "flash_attn": "on" },
  "api":   { "base_url": "", "key": "", "model": "" },
  "target": "anima",
  "max_tokens": 4000,
  "chat_template_kwargs": { "enable_thinking": false },
  "tagger": {                      // 前置反推
    "model": "",                   // 第一个模型
    "model2": "",                  // 第二个模型，留空自动挑一个不同的
    "threshold": 0.35,             // general 阈值（双模型时统一生效）
    "char_threshold": 0.85,        // character 阈值
    "limit": 60,                   // 最多吐多少个
    "auto": true,                  // 原词留空时自动先跑
    "pure": false,                 // true = 跳过反推，图直接进大模型
    "mode": "serial",              // single | serial | parallel
    "consensus_only": false        // true = 只把双模型共识喂进链路
  }
}
```

`enable_thinking` 必须留 false。Qwen3 系列开思考会把复核卡写完就停，八段根本出不来——这个坑踩过一次。

## 实测记录

同一个 9B，同一张图：

- Mode 2 / Anima：19.6 s，第 8 段 24 个标签，质量词、权重、否定词都没混进来
- **Mode 2 / 纯大模型档（`pure:true`）：28.3 s**，其中起模型 8 s、生成 16 s；日志首行「纯大模型：跳过标签反推」，`result.tagger` 为 `null`，八段齐全
- Mode 1 / Anima：28.0 s，元数据里的 `worst quality`、`Steps: 28`、`Lora hashes` 全部剥干净
- Mode 1 / IllustriousXL：30.4 s，七段中文齐全，标签走 IL 语法
- Mode 3 / Krea2：21.8 s，输出是一段连贯英文叙述，不是标签流
- **Mode 2 + 前置反推（WD14，全自动）：39.4 s**，其中反推 2.9 s、起模型 9.9 s、生成 26 s；第 8 段 38 个标签，把 tagger 给的 `stuffed_rabbit`（右下角灰兔玩偶）保留了下来，`cover_image` 这类误报被剔掉
- **Mode 2 + 双模型并发反推：31.5 s**，反推 2.2 s 出 52 个标签（42 个共识），第 8 段 26 个标签，`blurry`、`cover_image`、`grey_hair`、`blonde_hair` 全部没混进来
- **Mode 2 + 串联 + 只喂共识：23.0 s**，反推 2.0 s（52 出 / 42 进 / 10 丢），标签少导致上下文短、生成快，比全喂省 8.5 s；第 8 段自己补了 `A-line skirt`、`bed edge` 这类清单外的细节

反推这一环确实把长尾补上了：同一个 9B 纯靠看图时，`stuffed_rabbit` 时有时无；喂了 tagger 的召回列表后基本稳定出现。代价是上下文变长（多 46 个标签）、输出变长，单次从 19.6 s 涨到 39.4 s。

## 目录

```
prompt-prism-tool\
├── server.py          HTTP 服务 + 任务队列 + 三条链路
├── core\
│   ├── llm.py         llama-server 起停 + OpenAI 兼容流式客户端
│   ├── models.py      扫描 gguf 并配对 mmproj
│   ├── tagger.py      WD14 / Booru 反推（onnxruntime，脱离 ComfyUI）
│   └── prompt.py      按底模拼 system、按模式拼 user、拆输出
├── web\index.html     单页面板（无构建步骤）
├── rules\
│   └── lulu-prompt-prism\   规则库：SKILL.md、references、dist、data
├── docs\              界面截图
├── requirements.txt
├── 启动.bat
└── config.json        首次启动生成，本地路径，不提交
```

## HTTP 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/state` | 模型列表、反推模型列表、当前选择、通道状态 |
| POST | `/api/config` | 保存底模 / 模型 / API / 规则目录 / 反推模型 |
| POST | `/api/tagger` | `{image, model, run_mode, consensus_only, threshold}` → 标签串 + 带来源/分数的标签数组 + `dropped` |
| POST | `/api/run` | `{mode, target, backend, images[], meta, meta_source, prev_en, anchor}` |
| GET | `/api/progress?id=` | 进度 + 流式增量 + 结果 |
| GET | `/api/last` | 上次结果 |
| POST | `/api/model` | `{action:"start"\|"stop"}` |
| POST | `/api/api/test` | 试连 API |

## 已知限制

- 9B 会漏细节：同一张图两次跑，`blunt bangs`、`crossed legs` 时有时无；偶尔蹦出 `cozy atmosphere` 这种被规则禁止的抽象词。
- 27B 看得更准，但 `-c 32768` 会直接 OOM，必须压到 8192~12288，且 `-fa` 要写成 `-fa on`。
- 没配 mmproj 的纯文本模型能选，但读不了图，只会瞎编，别选。
- 多人图、复杂遮挡的属性归属仍是短板，交付前自己过一眼第 5 段。
- 这套规则对"未成年/年龄不明"有硬约束，`heretic` 去审查微调版不一定守得住，出图前检查。
- `pixai-tagger-v0.9` 阈值只有 0.30，容易同时吐出 `white_hair` / `grey_hair` / `blonde` 这种互相矛盾的项。双模型 + 只喂共识能挡住大部分（矛盾项通常落不到两个模型共识里），剩下的靠 9B 复核，别直接拿去出图。
- 反推只吃图 1。Mode 3 不做反推。

## 更新记录

### v1.1 — 2026-12-09

- 顶部新增第三条通道**「纯反推」**：不接任何大模型，只跑 tagger 出 booru 标签串，可单模型 / 串联 / 并发，独立阈值与结果面板
- 角色兜底：本地 tagger 给不出角色（空或低于阈值）时，调火山方舟视觉模型反推角色名，插到标签串最前，卡片标明来源与置信度
- **API 模式（Mode 1 / 2 / 3 走大模型）也读角色名**：与「纯反推」共用同一套判定，本地 `category==4` 标签优先，低于阈值再问豆包；两边都给不出就把角色留空（结果区标「未识别（留空）」），提示词里明令禁止编造角色或作品标签
- 豆包的**地址 / Key / 模型名改成界面可填**，带「保存 / 试连 / 清除 key」；Key 写本地凭据文件，不进仓库
- 修复：`…/api/v3` 结尾的接口地址不再被重复拼成 `/v1/chat/completions`（方舟直连从 404 变可用）
- 修复：豆包补的角色与本地标签重名时只提前、不新增，避免标签串出现两个同名项
- 默认模型改为 `doubao-seed-2-1-lite-260915`，并提醒需先在方舟「开通管理」里开通模型
- 页头显示版本号 `v1.1`
- 新增 **`LuLu启动器.exe`**：一个窗口管启动、开页面、检查更新、拉更新、改端口；exe 自带 Python 运行时与 onnxruntime，目标机器不用装环境（源码见 `launcher.py` / `updater.py`）
- 修复：打包成 exe 后启动会闪黑框——端口归属查询从 `netstat` 改成系统 API 直查（`iphlpapi`），其余子进程补 `CREATE_NO_WINDOW`，打开页面改走 ShellExecute
- 启动器拆成两层：`entry.py`（打 exe 的引导层）+ `launcher.py`（界面，放磁盘上）。以后改界面不用重新打包，跟着更新走
- 打包好的启动器挂在 [Release](https://github.com/373AA/prompt-prism-tool/releases/tag/v1.1)：`LuLu-Prism-Launcher-v1.1.zip`，55 MB，解压即用

### v1.0

- 三模式（Mode 1 带原词 / Mode 2 纯图 / Mode 3 Diff）× 四底模（Anima / IllustriousXL / Krea2 / Moss）
- 前置 booru 标签反推（WD14 / PixAI v0.9 / PixAI v1.0），单模型、双模型串联、双模型并发
- 本地 llama-server 自动起停、gguf 扫描与 mmproj 配对；OpenAI 兼容 API 双通道
- 首次启动环境自检向导：五项检测 + 一键补依赖 / 下权重

## 来源与致谢

本工作台的提示词体系——`rules/lulu-prompt-prism/` 下的八段规范、四个底模各自的写法、Mode 1 / 2 / 3 的分工、IllustriousXL 的标签表与查表降级——来自 **Lulu Prompt Prism**：

- **Civitai 模型页**：<https://civitai.red/models/3075151/lulu-lulu-prompt-prism-image-to-prompt>
- **作者**：Lulu_Asuka

上游项目是一套写给大模型读的规则包：把图和模板贴进对话，就能出中文解析 + 英文提示词。本仓库在它基础上做了三件事——把规则固化成能直接跑的 HTTP 服务；把「贴模板」那一段换成结构化链路（标签反推 → 四轮视觉复核 → 八段输出 → 一键复制）；补了本地 llama-server 的自动起停、gguf 扫描与 mmproj 配对。

只想用提示词、不想装环境的，直接用上游那个模型页就够了，和这个仓库并不冲突。要是这里的链路跑到你满意，顺手回去给原项目点个赞。

## 许可

MIT，署名沿用上游：Copyright (c) 2026 Lulu_Asuka。见 [LICENSE](LICENSE) 与 [rules/lulu-prompt-prism/LICENSE](rules/lulu-prompt-prism/LICENSE)。