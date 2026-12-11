# LuLu 棱镜工作台

**v1.1** · 2026-12-09 · [下载现成包](https://github.com/373AA/prompt-prism-tool/releases/latest) · [更新记录](#更新记录)

把一张（或一对）参考图，按 **lulu-prompt-prism** 那套规则反推成目标底模能吃的英文正向提示词。三个模式、四个底模，本地模型和云端 API 随便切。

v1.1 多了**第三条通道「纯反推」**：整条链路里没有大模型，只跑 tagger 出 booru 标签串，2-4 秒一次、不占显存；角色那段本地认不出来时，再问一次豆包（火山方舟）的视觉接口把名字补上。

![界面](docs/ui.png)

> 上游项目：[Lulu Prompt Prism · 图片反推神器](https://civitai.red/models/3075151/lulu-lulu-prompt-prism-image-to-prompt)（Civitai，作者 Lulu_Asuka）。本仓库是在它那套规则上加的可运行外壳——规则原文在 `rules/lulu-prompt-prism/`，来源见[文末](#来源与致谢)。

## 五分钟跑起来

按你的情况挑一条，三条路的终点一样：浏览器里出现工作台。

| 你的情况 | 怎么做 | 要装什么 |
|---|---|---|
| 只想用，机器上没有 Python | 下 [Release 包](https://github.com/373AA/prompt-prism-tool/releases/latest)（58 MB），解压，双击 `LuLu启动器.exe` | 什么都不用装 |
| 机器上已有 Python 3.10+ | `git clone` → `pip install -r requirements.txt` → `python server.py` | 四个包，约 200 MB |
| 想改代码 | 同上，改完用启动器里的「立即更新」推拉 | 同上 |

**路径一 · 不装 Python**

从 [Releases](https://github.com/373AA/prompt-prism-tool/releases/latest) 下 `LuLu-Prism-Launcher-v1.1.zip`，解压到任意目录，双击里面的 `LuLu启动器.exe`。窗口一开就自动起服务、自己开浏览器，左边绿点表示在跑。

exe 里带了 Python 运行时和 onnxruntime。它本身只是个壳（`entry.py`），负责找到同目录的 `launcher.py` 跑起来——界面代码在磁盘上，跟着更新走，改界面不用重新打包。

**路径二 · 用 Python 跑**

```
git clone https://github.com/373AA/prompt-prism-tool.git
cd prompt-prism-tool
pip install -r requirements.txt
python server.py
```

浏览器打开 <http://127.0.0.1:8792>。依赖只有 `onnxruntime` `numpy` `pillow` `requests` 四个，没有 torch。也可以双击 `启动.bat`（先找本目录的 `.venv` / `venv`，再找系统 Python，端口读 `config.json`）。

**端口被占了**：启动器状态栏右边直接改，回车即按新端口重启；配置的端口被别的程序占用时，它自己往后找空端口并在日志里说明。命令行方式加 `--port 8898`。

### 第一次打开：缺什么补什么

首次打开会盖一层向导，挨个查五行——Python 依赖、llama-server、本地模型 + mmproj、反推权重、提示词规则库。绿色=就绪，黄红=缺，补完才进主界面。

- 依赖那几项点一下就 pip 直装，**只补缺的**，不动你环境里已有的版本
- llama-server 和模型动辄几百 MB 到几 GB，只列名称和体积，点哪个下哪个；带进度条，支持 Range 的源能续传
- 下载源都做了双备份：HuggingFace 走 `hf-mirror` 优先、官方兜底；GitHub 走直连、`gh-proxy` 兜底。**20 秒跑不到 2 MB 就自动换源**。本机开着 Clash 之类（探测 7897 / 7890 / 10809 / 1080）会自动接管——实测同一个包直连 0.05 MB/s，走 `127.0.0.1:7897` 是 32 MB/s

不想看向导就点右上角状态栏那行「环境缺 N 项」，随时能再打开。命令行也能查：

```
curl http://127.0.0.1:8792/api/env          # 五项状态 + ready
curl http://127.0.0.1:8792/api/env/catalog  # 可下载清单（含是否已装）
```

## 还差什么：下载清单

模型本体不进仓库（几个 GB，各家许可证也不一样）。向导里能点按钮下，这张表留作手动备份和来源核对。

| 用途 | 下什么 | 在哪 | 注意 |
|---|---|---|---|
| 出提示词 · 必需 | `QwenPaw-Flash-9B-heretic-MTP` 的 `Q6_K` + 同仓库 `mmproj-*.gguf` | [daydreamwarrior/QwenPaw-Flash-9B-heretic-MTP-GGUF](https://huggingface.co/daydreamwarrior/QwenPaw-Flash-9B-heretic-MTP-GGUF) | **mmproj 必须一起下**，少了读不了图，报错只有一句 `image input is not supported`。16G 显存实测占 11.75 GB |
| 推理后端 · 必需 | `llama-server.exe` + 同包 dll | [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) | N 卡挑 `win-cuda-x64-*`，解压即用。CUDA 运行库在包里，不用另装 |
| 反推模型 · A | `model.onnx` + `selected_tags.csv` | [SmilingWolf/wd-eva02-large-tagger-v3](https://huggingface.co/SmilingWolf/wd-eva02-large-tagger-v3) | 1.26 GB + 308 kB。两个文件要改成**同名**（建议 `wd-eva02-large-tagger-v3.onnx` + 同名 `.csv`），放同一目录；不改名找不到配对，扫不到 |
| 反推模型 · B | `model.onnx` + `selected_tags.csv` | [deepghs/pixai-tagger-v0.9-onnx](https://huggingface.co/deepghs/pixai-tagger-v0.9-onnx) | 1.2 GB。同样改成同名，而且**必须保留 `pixai-tagger-v0.9` 前缀**——代码靠文件名选 pixai 的预处理（灰底、取第 3 个输出）和 0.30 阈值，改成别的名字会按 WD14 跑，标签全乱 |

HuggingFace 直连慢就把域名换 `hf-mirror.com`，一般能跑满带宽；ModelScope 上这两个 tagger 也有同名镜像。

反推模型那两个是**可选**的——不放也能用，只是少一层「先把图翻成 booru 标签」的前置召回。表格前两项是跑通的最小集合。

放好之后：

- `.gguf` 和 `mmproj` 丢进 `model_roots` 指的目录，面板点「重扫」就能看到
- `.onnx` + 同名 `.csv` 丢进 `taggers\`；已经有自己的 ComfyUI 插件目录，就把路径一行一个写进 `taggers.extra.txt`（本机用的，不进仓库）
- 名字不只是配对用的：`pixai-*` 走灰底 + 取第 3 个输出、`camie-*` 走 ImageNet 归一化、其余按 WD14（白底、NHWC、不除 255）。改名前先看一眼前缀

## 三条通道

顶部那排按钮。前两个走大模型，「纯反推」不接大模型、单独一套面板。

**本地模型**（默认）

自动扫描 `model_roots` 下所有 gguf，给每个模型配对同族的 `mmproj`。点「开始反推」才起 llama-server，跑完自动卸载，不占显存；勾「跑完不卸载」可以连跑多张。

实测（RTX 5080 16G，同一张单人图，Mode 2）：

| 模型 | 量化 | 显存 | 单次 |
|---|---|---|---|
| QwenPaw-Flash-9B-heretic-MTP | Q6_K + mmproj | 11.75 GB | 19.6 s |
| Qwen3.8-27B | IQ3_S + mmproj | 15.3 GB | 26.8 s |

**API**

任意 OpenAI 兼容接口：官方、DeepSeek、通义、豆包、中转站都行。填 `base_url`、`key`、模型名三项，支持 `data:image/...` 视觉输入，点「试连」发一条最小请求验证。

![API 通道与接口设置](docs/api.png)

设置区打开就是上面这样：本地模型那组（gguf、mmproj、启动/卸载/重扫）、API 那组（地址/Key/模型名/保存/试连），下面接「豆包角色识别」三项。截图里 Key 只显示「已保存（留空不改）」，不回显明文。

> 这台机器直连 `api.openai.com` 会超时，用中转站或国内厂商的兼容端点更省事。

## 纯反推（不接大模型）

图进去，booru 标签串出来，直接能粘进 WebUI。一次 2-4 秒，不占显存，不用等模型加载。

![纯反推](docs/pure-tag.png)

上面是实跑：PixAI v1.0 单模型 3.9 秒出 56 个标签，角色那段本地自己认出 `hatsune_miku`（0.955），没走到豆包。

两个模型并发时，两边都认的标签排前面（白色 chip），只有一个认的标灰、悬停能看是哪个模型和分数；角色标签单独用绿色区分。

**角色补全**：判别式模型的长尾盲区——不认识的角色那一段经常空着或给个低分糊弄。所以加了一层兜底：角色最高分低于阈值（默认 0.5，界面可调）时，把图发给视觉大模型问一次，认出就插到标签串最前面。`original` / `oc` 这类不算角色名（意思是「没出自任何作品」），直接跳过。

**先裁人头再问**：全身图里脸只有几十像素，直接丢给大模型经常认不出，也容易撞内容审查。所以问之前先跑一轮检测，把人头裁出来再发：

1. **粗定位**：`headhair_y8m.onnx`（ADetailer 的 Anzhc HeadAndHair，转成 ONNX）找「整个人头 + 头发」的框；
2. **细收紧**：在这个框里再跑一次 `face_yolov8n.onnx`，用脸框按「往上 1.25、左右 0.55、往下 0.4」外扩，得到最终人头框（长马尾被带到腰上的情况也能收回头部）；
3. **兜底**：粗定位失败就在整图上找人脸，再外扩；两级都找不到就按原图发，不阻断流程。

裁好的图补成方图、缩到 768 再发，token 更省、认得更准。卡片上会标「已裁人头 Npx」，没裁成则显示原因（画面里没找到人头 / 没装模型）。两个 ONNX 放在 `models/detect/`，缺了自动退回原图；想自己重新导出就用 `scripts/export_detect_models.py`（要带 torch 的 python，比如 Forge 那个）。

补进来的角色在「角色」卡片里标明来源（API 大模型补的 / 反推模型给的 / 没认出来）和置信度，不和本地结果混在一起。没配 key 也能用纯反推，只是角色这步跳过。

**词典归一化**：大模型报出来的名字经常和站点写法不一致（`Saber` 该是 `saber_(fate)`、`Ganyu` 该是 `ganyu_(genshin_impact)`），直接写进提示词会变成空气标签。所以项目内置一份 danbooru 角色词典（`data/danbooru.csv`，40931 个 `category=4` 角色、5890 条带别名，3.4 MB），豆包给出结果后按四步收敛：

1. **精确**：标签本身在词典里，直接用；
2. **别名**：拿别名表反查（`saber` → `saber_(fate)`）；
3. **角色_(作品)**：同名角色靠作品名消歧，作品名也认首字母缩写（`Sword Art Online` → `sao`，对上 `asuna_(sao)`）；
4. **前缀**：取该名前缀下使用量最高的形态，优先无括号基础名，没有就取 `角色_(作品)`（门槛 1000 次，`Artoria Pendragon` → `artoria_pendragon_(fate)`）。

四步都没命中就标「词典未收录」并保留大模型原词，不硬改。卡片上会显示走了哪一步（词典确认 / 按别名校正 / 按作品校正 / 按前缀取最高频），出问题时一眼能看出是大模型认错还是词典没收录。词典只在角色兜底那一步生效，本地 tagger 的结果不受影响。

**Key 怎么配**：角色识别默认沿用上面「API」那组地址、Key、模型，不用第二份凭证——API 填一次，两边都能用。想让它单独指到火山方舟，就在 `config.json` 的 `charid` 段写 `"source": "ark"`，那时才回到旧通道：环境变量 `ARK_API_KEY` 优先，其次项目外凭据文件 `~/.ark_key`，最后 `charid.key`。

默认模型跟着 API 那组走；旧方舟通道的默认值是 `doubao-seed-2-1-lite-260915`，地址 `https://ark.cn-beijing.volces.com/api/v3`。

> 用方舟时，光有 Key 还调不通，得先在控制台「开通管理」里把模型开通，否则报 `has not activated the model`。

主链路的 Mode 1 / 2 / 3 也读角色名，判定跟纯反推共用：本地 `category==4` 标签优先，低于阈值再问 API 大模型；两边都给不出就把角色留空，结果区标「未识别（留空）」，提示词里明令禁止编造角色或作品标签。

**原图留档**：每次反推用到的那张图会原样存一份到 `output\images\`，文件名 `时分秒_来源.png`，来源是 `pure`（纯反推面板）/ `tagger`（面板试反推）/ `run`（主链路自动反推）。扩展名按文件头判断，`miku.png` 里其实是 JPEG 也会存成 `.jpg`。同一张图在一个进程里只存一次（内容哈希去重），所以「面板反推一次 + 再点开始反推」只留一份。页头右上角「输出」直接打开这个目录。`output\` 在 `.gitignore` 里，不进仓库也不进分发包，攒多了自己删。

## 前置反推（可选）

**没有原始提示词/元数据时，先用判别式 tagger 出一版标准 booru 标签，再交给大模型。** 不依赖 ComfyUI，直接 `onnxruntime` 调权重。

原词框上方是一整块：模型下拉、阈值、反推按钮，加三个互斥跑法（单模型 / 双模型·串联 / 双模型·并发），下面是「原词留空时自动反推」「只喂共识」两个开关，再下面一行「认不出角色时问 API 大模型」。勾着自动那条，直接点「开始反推」也会先跑一遍 tagger。

- 反推结果**填进原词框但标成候选标签**，链路里以「判别式模型给的候选 booru 标签，只当召回参考」的身份出现，要求逐条回图找证据、错的删、重复合并，`blurry`/`lowres`/`cover image` 一律不采纳
- 填进去后可以手动删改，改完再跑——这就是「先反推给人看，再交给 9B」的半自动用法
- **角色识别跟着反推一起跑**：本地 `category=4` 标签最高分低于 `char_min`（默认 0.5）时，把图发给豆包问一次角色名。「认不出角色时问豆包」可以关掉这一跳（存 `tagger.char_api`），和纯反推页共用同一个开关，勾哪边都同步

**只跑反推、跳过视觉模型**：原词框上方那个「仅用大模型」按钮，一键把前置反推整段关掉，图直接从像素进视觉模型。打开后模型下拉、阈值、跑法、两个开关整体置灰，原词框提示改成「纯大模型档可留空」。配置存 `tagger.pure`，也可以在 `/api/run` 里传 `"pure": true` 只对单次生效。

代价是丢掉 tagger 那层长尾召回（`stuffed_rabbit` 这类小物件不如喂了标签稳），换来单次 28.3 s（有反推常见 39 s 上下）和零额外权重加载——只带 `.gguf` + `mmproj` 也能跑通。

现成模型（扫 `taggers\` 和 `taggers.extra.txt` 里列的目录，`.onnx` + 同名 `.csv` 配对即认）：

| 模型 | 来源 | 预处理 | 默认阈值 | 实测（CPU，448×448） |
|---|---|---|---|---|
| `wd-eva02-large-tagger-v3` | WD14-Tagger | NHWC、RGB→BGR、白底、**不除 255** | gen 0.35 / char 0.85 | 2.9 s / 46 标签 |
| `pixai-tagger-v0.9` | Booru-Tagger | NCHW、灰底 128、`/255` + `(x-0.5)/0.5`、取第 3 个输出 | gen 0.30 / char 0.85 | 3.1 s / 53 标签 |
| `pixai-tagger-v1.0-448` | 自备（见下） | NCHW、黑底 0、BILINEAR、`(x-0.5)/0.5`、单输出 logits 走 sigmoid | gen 0.35 / char 0.27 | 3.6 s / 32 标签 |

**pixai v1.0** 是 2025 年 9 月的新版，30877 个标签（v0.9 是 13461），把版权/IP、画风、meta 分段了。同一张图对服装版型、镜头角度的召回明显更细，还会纠正 v0.9 的错标（同一张白发图 v1.0 给 `white_hair`，v0.9 给 `blonde_hair`）。它和 v0.9 判若两模型，代码按「输出数量」分流：只有一个输出就走 v1.0 分支（黑底 + sigmoid）。

权重要自己下，`taggers\` 下放三个文件：

```
taggers\pixai-tagger-v1.0-448.onnx        388 KB    ← fp32.onnx 改名
taggers\fp32.onnx.data                    1846 MB   ← 必须保持这个文件名
taggers\pixai-tagger-v1.0-448.csv         0.9 MB    ← 从 config.json 转的标签表
```

来源是 [HentaiSL/pixai-tagger-v1.0-onnx-1008-672-336-ft](https://huggingface.co/HentaiSL/pixai-tagger-v1.0-onnx-1008-672-336-ft) 的 `448-ft/onnx/`。**`.data` 千万别跟着 onnx 改名**——ONNX 内部把外部权重路径写死成 `fp32.onnx.data`。csv 不用自己造：只放 `fp32.onnx` + `config.json`，启动时按 `tags` / `tags_split` 现生成。

官方阈值给 0.17，实测太松（80 条打满、一堆 0.2 分噪音）；0.35 是拐点，和 WD14 一致，方便双模型对齐。

代码里还留了 `camie`（ImageNet 归一化、取第 2 个输出）和 `cl-tagger v1/v2`（SigLIP2 直缩 384）分支，把对应权重和 metadata 放进两个 `models\` 目录就会自动出现在下拉里。

> CPU 跑是故意的：1.2 GB 模型搁显卡要占 1.5 GB，和 9B 的 11.75 GB 抢 16G 显存容易顶掉。CPU 两三秒，换整条链路不 OOM。

### 三种跑法

配置存 `tagger.mode`：

| 跑法 | 行为 | 适用 |
|---|---|---|
| `single` | 只跑第一个下拉选的模型 | 追速度，或只信任某一个 |
| `serial` | 先跑第一个再跑第二个，**模型常驻**，第二次起不重载 | **默认推荐**，热跑 2.0 s |
| `parallel` | 两个同时跑 | 只在冷启动时和串联差不多，热跑反而慢 0.35 s |

第一个下拉下面还有一行「第二个」，只有双模型时出现。**两个下拉任何时候都能改**——双模型是多跑一个，不是把第一个锁死（存 `tagger.model2`）。边界都兜住了：第二模型没选 → 自动挑个不同的；选成和主模型同一个 → 自动换；权重文件被删了 → 自动兜底；换主模型正好撞上 → 第二模型自动挪开。

**两个模型各有阈值框**：第一行是主模型（`tagger.threshold`），第二下拉右边是第二模型（`tagger.threshold2`），默认填该模型出厂值，换模型时跟着变。这样 WD14 可以 0.35 吃满召回，PixAI 单独拧到 0.55 只留硬证据。

实测（同一张图，WD14 固定 0.35，只动 PixAI）：

| PixAI 阈值 | PixAI 标签 | 合并 | 共识 | 丢弃 |
|---|---|---|---|---|
| 0.30 | 53 | 57 | 42 | 15 |
| 0.35 | 48 | 52 | 42 | 10 |
| 0.55 | 34 | 49 | **31** | 18 |

阈值放到 0.55 后共识从 42 掉到 31，砍掉的多是两家不一致的低分项——想收紧就调这里，比事后手工删省事。

三种跑法共用同一份 session 缓存（按权重路径缓存），来回切不用重新加载 1.2 GB 权重。

| 跑法 | 标签数 | 共识 | 冷启动 | 热跑 |
|---|---|---|---|---|
| 单模型 | 46 | — | 2.25 s | 1.0 s |
| **双模型串联** | **52** | **42** | **3.99 s** | **2.02 s** |
| 双模型并发 | 52 | 42 | 6.4 s | 2.37 s |

> 反直觉但有数据：CPU 上串联比并发快。两个 1.2 GB 模型并行互抢内存带宽，1.0 + 1.2 s 的串行只要 2.0 s，并行的墙钟却要 2.37 s。**默认用串联。**

### 只喂共识

勾上之后，多模型结果里只有**两个模型都认**的进提示词，单模型才认的长尾不喂、但仍然完整返回：

- 绿色胶囊 = 进了提示词，灰色划线 = 被丢弃（悬停看是哪个模型认的、多少分）
- 丢掉的不白丢：胶囊区标题右边有「复制」，按 `a, b, c` 拼成一行进剪贴板，想挑回来粘回原词框就行；走自动反推时右侧提示词卡底部也会长出一块「本次丢弃 N 条」，同样带复制
- 原词框里只有共识块，不把不要的塞给 9B

提示词措辞也跟着换：告诉模型这些是双模型共识、置信较高但仍要回图确认归属，并补一句「单模型才认出的长尾已被剔除，若图上看到清单外的明显细节，直接按图像补写，不要因为清单里没有就不写」，防止它被剪短的清单带偏。

实测（串联 + 只喂共识，0.35 / 0.35）：反推 2.0 s 出 52 条、进 42、丢 10；全链路 Mode 2 共 **23.0 s**，比全喂的 31.5 s 快 8.5 s，八段齐全，第 8 段自己补了 `A-line skirt`、`bed edge` 这种清单外的细节。

明细也走接口：`POST /api/run` 跑完，`GET /api/last` 的 `result.tagger.dropped_tags` 是原始下划线形式的字符串数组，`result.tagger.dropped` 是条数。

## 三个模式

| 模式 | 输入 | 用途 |
|---|---|---|
| **Mode 2 纯图** | 一张原图 | 从零反推，最常用 |
| **Mode 1 带原词** | 一张原图 + 原始提示词或生成元数据 | 跨模转换。吃 WebUI/Forge 的 PNG Info、Civitai 的 Prompt 块、ComfyUI JSON、NovelAI 元数据，自动剥质量词、Steps、LoRA 哈希 |
| **Mode 3 Diff** | 图 1 原图 + 图 2 成品 + 上一轮完整英文 | 图差口气时局部改词，只动该动的槽位 |

切模式时左侧面板跟着变，下面三张是同一套界面的三种形态。

**Mode 2 纯图** —— 只有一个图槽，见页首那张。

![Mode 1 带原词](docs/mode1.png)

**Mode 1 带原词** —— 图槽下面多出原词框，直接粘 WebUI/Forge 的 PNG Info（含 `Steps / Sampler / CFG / Seed / Model / LoRA`），跑之前自动把步子、采样器、LoRA 哈希这些跟画面无关的字段剥掉。

![Mode 3 Diff](docs/mode3.png)

**Mode 3 Diff** —— 两个图槽（原图 + 成品），原词框换成「上一轮完整英文提示词」，按钮变成「生成差异修正」。

## 角色锚定（换人 / 换衣）

左侧面板最下面那块「角色锚定（可选）」，把原图里的人换成指定 LoRA 角色或指定服装。三个模式都生效。

**接管范围**决定动哪几个槽位：

| 范围 | 身份（脸/发色瞳色/兽耳角翼尾） | 服装与配饰 | 体型 |
|---|---|---|---|
| **整套换人** | 换成目标角色 | 换成默认服装描述 | 跟原图 |
| **只换头保原衣** | 换成目标角色 | 照抄原图 | 跟原图 |
| **只换衣保原脸** | 照抄原图 | 换成目标服装 | 跟原图 |
| **逐槽判断** | 不指定，交给模型按每个槽位自己判 | | |

填法：

1. **触发词**：LoRA 的触发词，可空、可多个（逗号分隔），会原样嵌进第 8 段，权重和调用词不进正文。
2. **角色公共描述**：英文写身份特征，例 `YASHU, fair skin, turquoise blue eyes, long pointed elf ears, long dark eyelashes, and lightly flushed cheeks.`。整套换人时原图的发色、瞳色、兽耳、角、翼、尾会被一起剥掉。
3. **服装触发词 / 默认服装描述**：有描述就整段重写服装（含配饰）；只给触发词、不给描述时只保留该词，其余穿戴继承原图，不会凭空编一套新衣。
4. **锚定目标位置**：多人图填观者左/中/右，单人留空。

两个行为要清楚：

- **锚定单独跑第二轮。** 第一轮只按原图反推，拿准画面事实；第二轮再单独发一次「把这份英文里的身份/服装换成目标」给模型，只输出替换后的完整英文。所以结果页第 1–7 段是原图诊断，第 8 段才是换人后的提示词，标题会标「（换人后）」，替换前的原文在「原始输出」里。
- **锚定优先于角色识别。** 第一轮识别成谁都不影响最终结果：第二轮不认原角色名，第 8 段也不会写它。
- **整块留空就不换人。** 只有「接管范围」选了值、下面几栏全空，等于没填，按原图如实还原。

也可以直接把别处写好的整段（含 `【目标角色 LoRA 锚定信息】` 和 `【接管范围】…`）粘进「原始提示词」框，会自动拆到下面的表单里，不会当成元数据喂给模型。

## 四个底模

顶部点一下就换，只影响 system 里加载哪份规范，不用重启：

- **Anima** — Gelbooru/Danbooru 标签流，单人顺序、多人逐人绑定
- **IllustriousXL** — Danbooru 标签流，带 `category=0` 原词直出与三阶查表降级
- **Krea2** — 连贯英文段落，不是标签
- **Moss** — 与 Krea2 共用同一套叙述规范

## 配置

首次启动生成 `config.json`（已在 `.gitignore`，不提交）：

```jsonc
{
  "port": 8792,                                              // 服务端口
  "skill_dir": "./rules/lulu-prompt-prism",                  // 规则目录，留空用包内默认
  "llama_exe": "C:\\llama.cpp\\llama-server.exe",
  "model_roots": ["C:\\models\\gguf"],                       // 可多个
  "local": { "port": 8091, "ctx": 32768, "ngl": 99, "flash_attn": "on" },
  "api":   { "base_url": "", "key": "", "model": "" },
  "target": "anima",
  "max_tokens": 4000,
  "chat_template_kwargs": { "enable_thinking": false },
  "tagger": {
    "model": "",              // 第一个模型
    "model2": "",             // 第二个，留空自动挑一个不同的
    "threshold": 0.35,        // general 阈值
    "char_threshold": 0.85,   // character 阈值
    "limit": 60,              // 最多吐多少个
    "auto": true,             // 原词留空时自动先跑
    "pure": false,            // true = 跳过反推
    "mode": "serial",         // single | serial | parallel
    "consensus_only": false   // true = 只喂双模型共识
  }
}
```

`enable_thinking` 必须留 false。Qwen3 系列开思考会把复核卡写完就停，八段根本出不来——这个坑踩过一次。

## 实测记录

同一个 9B，同一张图：

- Mode 2 / Anima：19.6 s，第 8 段 24 个标签，质量词、权重、否定词都没混进来
- **Mode 2 / 纯大模型档（`pure:true`）：28.3 s**，其中起模型 8 s、生成 16 s；日志首行「纯大模型：跳过标签反推」，`result.tagger` 为 `null`，八段齐全
- Mode 1 / Anima：28.0 s，元数据里的 `worst quality`、`Steps: 28`、`Lora hashes` 全剥干净
- Mode 1 / IllustriousXL：30.4 s，七段中文齐全，标签走 IL 语法
- Mode 3 / Krea2：21.8 s，输出是一段连贯英文叙述，不是标签流
- **Mode 2 + 前置反推（WD14，全自动）：39.4 s**，反推 2.9 s、起模型 9.9 s、生成 26 s；第 8 段 38 个标签，把 tagger 给的 `stuffed_rabbit` 保留了，`cover_image` 这类误报被剔掉
- **Mode 2 + 双模型并发：31.5 s**，反推 2.2 s 出 52 个标签（42 共识），第 8 段 26 个标签，`blurry`、`cover_image`、`grey_hair`、`blonde_hair` 都没混进来
- **Mode 2 + 串联 + 只喂共识：23.0 s**，反推 2.0 s（52 出 / 42 进 / 10 丢），比全喂省 8.5 s；第 8 段自己补了清单外的细节

反推这一环确实把长尾补上了：同一个 9B 纯靠看图时 `stuffed_rabbit` 时有时无，喂了 tagger 的召回列表后基本稳定出现。代价是上下文变长（多 46 个标签），单次从 19.6 s 涨到 39.4 s。

## 目录

```
prompt-prism-tool\
├── entry.py           exe 引导层：找到 launcher.py 就跑它
├── launcher.py        启动器窗口（可随更新覆盖，改界面不用重打包）
├── updater.py         更新器：git pull 优先，没 git 就下 zip 覆盖
├── 打包exe.bat        重新打 exe（建 venv + PyInstaller）
├── server.py          HTTP 服务 + 任务队列 + 三条链路
├── core\
│   ├── llm.py         llama-server 起停 + OpenAI 兼容流式客户端
│   ├── models.py      扫描 gguf 并配对 mmproj
│   ├── tagger.py      WD14 / Booru 反推（onnxruntime，脱离 ComfyUI）
│   ├── charid.py      角色名判定：本地标签优先，兜底问豆包
│   ├── chardict.py    角色词典归一化：精确 / 别名 / 角色_(作品) / 前缀四步
│   ├── keeper.py      反推原图留档：output\日期\，按内容去重
│   ├── env.py         环境自检与下载任务
│   └── prompt.py      按底模拼 system、按模式拼 user、拆输出
├── data\danbooru.csv  角色词典（40931 个角色，3.4 MB，随包分发）
├── output\images\     反推原图留档（本机，不提交）
├── web\index.html     单页面板（无构建步骤）
├── rules\
│   └── lulu-prompt-prism\   规则库：SKILL.md、references、dist、data
├── docs\              界面截图
├── requirements.txt
├── 启动.bat
├── taggers.extra.txt  额外的反推模型目录（本机，不进仓库）
└── config.json        首次启动生成，本地路径，不提交
```

## HTTP 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/state` | 模型列表、反推模型列表、当前选择、通道状态 |
| POST | `/api/config` | 保存底模 / 模型 / API / 规则目录 / 反推模型 / 端口 |
| POST | `/api/tagger` | `{image, model, run_mode, consensus_only, threshold}` → 标签串 + 带来源分数的标签 + `dropped` |
| POST | `/api/pure/tag` | 纯反推：`{image, run_mode, limit, char_min, char_api}` → 标签 + 角色卡 |
| POST | `/api/run` | `{mode, target, backend, images[], meta, meta_source, prev_en, anchor, char_api}` |
| GET | `/api/progress?id=` | 进度 + 流式增量 + 结果 |
| GET | `/api/last` | 上次结果 |
| POST | `/api/model` | `{action:"start"\|"stop"}` |
| POST | `/api/api/test` | 试连 API |
| GET | `/api/charid/status` | 角色识别是否可用 |
| POST | `/api/charid/key` · `/api/charid/test` | 保存豆包 key / 试连 |
| POST | `/api/output/reveal` | 在资源管理器里打开反推原图留档目录 |

## 更新

启动器窗口里「检查更新」看有没有新的，「立即更新」直接拉：目录是 git 仓库就走 `git pull --ff-only`，没有 git 就下分支 zip 覆盖。

覆盖只动代码——`config.json`、`models\`、`taggers\`、`bin\`、`logs\`、`runtime\`、`backup\` 一律跳过。本地有没提交的改动时不会闷头覆盖，先问一次，改过的文件备份到 `backup\<时间戳>\` 再对齐远端。更新完自动重启服务，窗口不用关。

命令行也行：`python updater.py check` / `python updater.py update [--force]`。

### 什么时候要重下整包

「立即更新」只换代码（`launcher.py`、`server.py`、`core\`、`web\`、`rules\` 这些）。`LuLu启动器.exe` 和 `_launcher\`（自带 Python 运行时、tkinter、onnxruntime）在跳过名单里，永远不会被更新换掉——这样更新不会把正在跑的运行时覆盖坏。代价是：要换 exe 或升级运行时，只能重新下 Release 包。

好消息是**包里不含任何用户数据**，所以正经做法是「原地覆盖」，不是「新目录 + 搬数据」：

- 包内剔除清单：`config.json`、`taggers.extra.txt`、`taggers\`、`models\`、`bin\`、`output\`、`logs\`、`runtime\`、`backup\`、`.buildenv\`、`dist\`、`build\`、`.git`
- 也就是说解压覆盖只会动 `core\ web\ rules\ docs\ data\` 和根目录那几个 py / bat / md，加上 `LuLu启动器.exe` 与 `_launcher\`

### 重下整包怎么不丢数据

1. 先彻底退出：托盘退出启动器，任务管理器里确认没有 `LuLu启动器.exe` 和 `python.exe`。exe 和 `_launcher\*.pyd` 被占用时覆盖会失败，解压到一半中断最难收拾。
2. 顺手把 `config.json` 复制一份到桌面（只有 1 KB，纯保险）。
3. 新包解压到**旧目录的上一层**，得到 `prompt-prism-tool\`，让内容盖进旧目录。目录名改过的话（比如叫 `LuLu`），就进 `prompt-prism-tool\` 全选 → 复制 → 粘进旧目录 → 选「替换目标中的文件」。
4. 核对 `config.json`、`taggers\`、`output\images\` 三样还在。
5. 双击 `LuLu启动器.exe`，看端口、模型路径、key 是不是原样。

数据到底存哪，重装时按这张表核对：

| 位置 | 内容 | 丢了会怎样 |
|---|---|---|
| `config.json` | 端口、模型路径、key、反推设置 | 要重新配一遍，几分钟 |
| `taggers\` | onnx 反推模型 + 标签表 csv | 要重下，几百 MB |
| `models\` | gguf 大模型 | 要重下，几 GB 起 |
| `bin\` | llama-server 运行时 | 向导能重下，1.4 GB |
| `taggers.extra.txt` | 指向外部模型目录的本机路径 | 要重填路径 |
| `output\images\` | 反推原图留档 | **不可再生，这个最要紧** |

三个容易踩的坑：

- **别「先删旧目录再解压」**。数据全在旧目录里，一删就没了。
- **别让解压套娃成 `prompt-prism-tool\prompt-prism-tool\`**。套一层之后启动器在上一层找不到 `launcher.py`，会弹「找不到 launcher.py，整个文件夹一起拷」。
- `git clone` 装的别用 zip 覆盖，会把工作区搞脏。直接 `git pull`，或者 `git fetch --all` 后 `git reset --hard origin/main`——`config.json`、`taggers\`、`output\` 都在 `.gitignore` 里，reset 不碰它们。

## 已知限制

- 9B 会漏细节：同一张图两次跑，`blunt bangs`、`crossed legs` 时有时无；偶尔蹦出 `cozy atmosphere` 这种被规则禁止的抽象词
- 27B 看得更准，但 `-c 32768` 直接 OOM，必须压到 8192~12288，且 `-fa` 要写成 `-fa on`
- 没配 mmproj 的纯文本模型能选，但读不了图，只会瞎编，别选
- 多人图、复杂遮挡的属性归属仍是短板，交付前自己过一眼第 5 段
- 规则对「未成年/年龄不明」有硬约束，`heretic` 去审查微调版不一定守得住，出图前检查
- `pixai-tagger-v0.9` 阈值只有 0.30，容易同时吐 `white_hair` / `grey_hair` / `blonde` 这种矛盾项。双模型 + 只喂共识能挡住大部分，剩下的靠 9B 复核
- 反推只吃图 1，Mode 3 不做反推
- 「立即更新」不换 `LuLu启动器.exe` 和 `_launcher\`，换 exe / 升级运行时得重下整包，按上面「重下整包怎么不丢数据」操作

## 更新记录

### v1.1 — 2026-12-09

- 顶部新增第三条通道**「纯反推」**：不接大模型，只跑 tagger 出 booru 标签串，可单模型 / 串联 / 并发，独立阈值与结果面板
- 角色兜底：本地 tagger 给不出角色时调火山方舟视觉模型，插到标签串最前，卡片标来源与置信度
- 内置 danbooru 角色词典（`data/danbooru.csv`），豆包给的标签按「精确 → 别名 → 角色_(作品) → 前缀」四步归一化，卡片标出走了哪一步；没收录就保留原词并标「词典未收录」
- 反推原图自动留档到 `output\images\`（按内容哈希去重），页头「输出」一键打开目录
- **API 模式（Mode 1 / 2 / 3）也读角色名**：与纯反推共用判定，本地 `category==4` 优先，再问豆包；两边都给不出就把角色留空，提示词里禁止编造角色或作品标签
- 豆包的地址 / Key / 模型名改成界面可填，带「保存 / 试连 / 清除」，Key 写本地凭据文件不进仓库
- 修复：`…/api/v3` 结尾的接口地址不再被重复拼成 `/v1/chat/completions`（方舟直连从 404 变可用）
- 修复：豆包补的角色与本地标签重名时只提前、不新增
- 默认视觉模型改为 `doubao-seed-2-1-lite-260915`，并提醒需先在方舟「开通管理」里开通
- 页头显示版本号 `v1.1`
- 新增 **`LuLu启动器.exe`**：窗口管启动、开页面、检查更新、拉更新、改端口；自带 Python 运行时与 onnxruntime，目标机器不用装环境
- 修复：exe 启动闪黑框——端口归属查询从 `netstat` 改成系统 API 直查（`iphlpapi`），其余子进程补 `CREATE_NO_WINDOW`，开页面走 ShellExecute
- 启动器拆两层：`entry.py`（打 exe 的引导层）+ `launcher.py`（界面，放磁盘上），以后改界面不用重新打包
- 打包好的启动器挂在 [Release](https://github.com/373AA/prompt-prism-tool/releases/tag/v1.1)：`LuLu-Prism-Launcher-v1.1.zip`，58 MB，解压即用
- 修复：角色锚定「整套换人」不生效。界面补「接管范围」下拉（整套换人 / 只换头保原衣 / 只换衣保原脸 / 逐槽判断），请求里带 `anchor.scope`，提示词新增【锚定执行要点】说明每个范围动哪些槽位
- 修复：启用换身份锚定时，识别出的原角色不再强令第 8 段沿用；tagger 也不再把它插到候选标签首位
- 新增：粘贴含 `【目标角色 LoRA 锚定信息】` 的整段文本时，自动拆字段到锚定表单并从原词框移除，不再当元数据整段喂进去
- 改成两段式：锚定启用时第一轮照常反推，第二轮单独发「只做替换」的请求（短 system、只回一个代码块），替换失败就保留第一轮并在警告里说明；第一轮原文在「原始输出」里可查

### v1.0

- 三模式（Mode 1 带原词 / Mode 2 纯图 / Mode 3 Diff）× 四底模（Anima / IllustriousXL / Krea2 / Moss）
- 前置 booru 标签反推（WD14 / PixAI v0.9 / PixAI v1.0），单模型、双模型串联、双模型并发
- 本地 llama-server 自动起停、gguf 扫描与 mmproj 配对；OpenAI 兼容 API 双通道
- 首次启动环境自检向导：五项检测 + 一键补依赖 / 下权重

## 来源与致谢

本工作台的提示词体系——`rules/lulu-prompt-prism/` 下的八段规范、四个底模各自的写法、Mode 1 / 2 / 3 的分工、IllustriousXL 的标签表与查表降级——来自 **Lulu Prompt Prism**：

- **Civitai 模型页**：<https://civitai.red/models/3075151/lulu-lulu-prompt-prism-image-to-prompt>
- **作者**：Lulu_Asuka

上游是一套写给大模型读的规则包：把图和模板贴进对话，就能出中文解析 + 英文提示词。本仓库在它基础上做了三件事——把规则固化成能直接跑的 HTTP 服务；把「贴模板」换成结构化链路（标签反推 → 四轮视觉复核 → 八段输出 → 一键复制）；补了本地 llama-server 的自动起停、gguf 扫描与 mmproj 配对。

只想用提示词、不想装环境的，直接用上游那个模型页就够了，和这个仓库并不冲突。要是这里的链路跑到你满意，顺手回去给原项目点个赞。

## 许可

MIT，署名沿用上游：Copyright (c) 2026 Lulu_Asuka。见 [LICENSE](LICENSE) 与 [rules/lulu-prompt-prism/LICENSE](rules/lulu-prompt-prism/LICENSE)。