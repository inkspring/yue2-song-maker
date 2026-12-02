# YuE2 Song Maker · 用 ComfyUI 从零生成一首歌

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)
![ComfyUI](https://img.shields.io/badge/ComfyUI-0.35%2B-6f42c1)

把「我想要一首 XX 风格的歌」变成仓库里一个能听的 `.flac` 文件。
基于 **YuE2** 模型（ComfyUI 原生节点）封装成一套可复用的 **Agent Skill + 命令行工具**：
需求澄清 → 歌词与风格设计 → 环境自检 → 生成 → 客观验收 → 返工，每一环都有可验证的检查点。

> 技能本体就是这个仓库：根目录下的 `SKILL.md` 是 Agent 的主入口，`scripts/` 是可独立运行的 CLI。

---

## 这个工程解决什么问题

YuE2 出歌很快（40 秒的歌约 25–30 秒），但第一次跑出来的结果**通常不能用**：

| 常见问题 | 本工程的解法 |
|---|---|
| 没有副歌、全曲一条直线 | 生成前检查歌词是否有 `[Chorus]` 标签（P0 拦截） |
| 歌词被唱成奇怪的东西 | 检查角色标注、行长、括号内容 |
| 歌比设定的短很多 | 说清「上限 vs 保证」，并给出精简提示词的方案 |
| 不知道自己听到的是成功还是失败 | 8 项客观指标验收，区分 P0/P1 |
| 换个 ComfyUI 版本就报参数缺失 | 向 `/object_info` 现场取 schema，不手抄参数清单 |
| 拿不到 ABC 乐谱 | 额外挂 `SaveText` 节点（ABC 节点本身 `output_node=False`） |

## 快速开始

```bash
git clone <this-repo> && cd yue2-song-maker

# 1) 环境自检（每次都做，必须看到「阻断 0」）
python scripts/doctor.py

# 2) 复制模板，改风格和歌词
cp templates/song-brief.example.json my-song-brief.json

# 3) 体检提示词（不占 GPU，能拦掉大部分低级错误）
python scripts/compose.py my-song-brief.json --dry-run

# 4) 出歌
python scripts/compose.py my-song-brief.json

# 5) 客观验收
python scripts/verify_song.py out/夜色温柔.flac --expect 120
```

`compose.py` 一次产出三个文件：`out/名字.flac`（48 kHz 立体声）、`out/名字.abc`（可编辑乐谱）、`out/名字.json`（seed / 参数 / 完整提示词的复现清单）。

## 目录结构

```
yue2-song-maker/
├── SKILL.md                     # Agent 主入口：工作流与三条铁律
├── settings.json                # 服务器地址、默认权重、采样参数
├── scripts/
│   ├── lib_yue2.py              # 共用库：ComfyUI 客户端 / prompt 构建 / 提示词体检
│   ├── doctor.py                # 环境自检（先跑这个）
│   ├── compose.py               # 出歌主流程
│   ├── verify_song.py           # 客观验收
│   └── pack.py                  # 打成可上传 WorkBuddy 的技能 zip
├── templates/
│   └── song-brief.example.json  # 唯一输入格式（brief）
├── references/                  # 6 篇按需参考资料
│   ├── 01-generation-pipeline.md
│   ├── 02-acceptance-metrics.md
│   ├── 03-troubleshooting.md
│   ├── 04-rights-and-release.md
│   ├── 05-prompt-cookbook.md
│   └── 06-packaging.md
├── LICENSE                      # MIT（仅覆盖本仓库代码与文档）
└── README.md
```

## 工作流（详见 `SKILL.md`）

1. **确认四件事**：时长 / 语言与风格 / 词是谁的 / 要不要乐谱
2. **环境自检**：`doctor.py`，必须「阻断 0」
3. **写 brief**：唯一输入文件，风格按「语言, 流派, 人声, 配器, 情绪, BPM」堆叠，歌词必须有段落标签
4. **体检**：`compose.py --dry-run`，有 P0 就改
5. **生成**：`compose.py`
6. **验收**：`verify_song.py`，指标全绿 ≠ 好听，审美由人判断

## 验收指标（`verify_song.py`）

| 指标 | 正常范围 | 越界含义 |
|---|---|---|
| 采样率 | 48000 | 管线接错 |
| 峰值 / 削波 | −3~0 dBFS / 0% | 破音 |
| RMS | −25~−10 dBFS | 无声或压爆 |
| 静音占比 | < 20% | 生成中断 |
| 左右相关 | < 0.99 | 假立体声 |
| 高频滚降 | 11~18 kHz | < 8 kHz = 高频被砍 |
| 分段起伏 | > 2 dB（>40s） | 一条直线，没副歌 |

> 指标全绿只证明「技术上没有明显缺陷」，**不证明好听**。审美必须由人判断。

## 作为 WorkBuddy 技能上传

```bash
python scripts/pack.py            # 体检 + 打包到 dist/yue2-song-maker.zip
```

产出 `dist/yue2-song-maker.zip`，上传到 WorkBuddy 客户端「技能 → 添加技能 → 上传技能」。
包结构要求顶层直接是 `yue2-song-maker/SKILL.md`，`pack.py` 会自动校验。
完整规范见 `references/06-packaging.md`。

## 依赖

- **ComfyUI 0.35.0+**（推荐 0.37+），内置 YuE2 节点
- **YuE2 权重**（不进本仓库）：`yue2_3b_int8_convrot.safetensors`（日常）/ `yue2_3b_bf16.safetensors`（定稿），放 `ComfyUI/models/checkpoints/`
- **Python 3.8+**：出歌只需标准库；验收需要 `numpy` + `soundfile`
- （可选）`ffmpeg` —— 只影响做 MV / 转码

权重来源：<https://www.modelscope.cn/models/Comfy-Org/Yue2>

## 已知限制

- **14 kHz 以上基本没内容**（YuE2 声码器带宽上限）。短视频无影响，无损发行是短板。
- `seconds` 是**上限不是保证**，模型经常提前收尾（正常行为）。
- 纯器乐效果一般 —— YuE2 是唱歌模型。
- `compose.py` 只适配 ComfyUI（路线 A）；走 yue2.cpp 时手动生成后仅用 `verify_song.py` 验收。
- 模型权重是 **CC BY-NC 4.0 + 附加授权**：个人可自由使用并变现生成物，机构商用需另行许可。详见 `references/04-rights-and-release.md`。

## 许可证

本仓库的**代码与文档**采用 [MIT License](LICENSE)。

**YuE2 模型权重**不包含在本仓库中，其许可为 **CC BY-NC 4.0 + 附加授权**，与本仓库的 MIT 许可相互独立。使用、分发或商用生成物前请自行阅读并遵守权重许可。

## 作者

inkspring
