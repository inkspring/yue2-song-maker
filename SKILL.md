---
name: yue2-song-maker
description: 从零生成一首带人声的完整歌曲（YuE2，本地 ComfyUI 或 yue2.cpp 均可）。当用户想「写一首歌」「生成音乐」「做一首带歌词的歌」「给视频配一首原创 BGM」，或提到 YuE2、AI 写歌、歌词配曲、人声合成时触发。覆盖：需求澄清 → 歌词与风格设计 → 环境自检 → 生成 → 客观验收 → 返工。
description_zh: 从零生成一首带人声的完整歌曲。覆盖需求澄清、歌词与风格设计、环境自检、生成、客观验收与返工全流程，基于 YuE2 模型。
description_en: Generate a complete song with vocals from scratch using the YuE2 model. Covers requirement clarification, lyrics and style design, environment checks, generation, objective acceptance, and rework.
version: 1.0.0
author: inkspring
display_name: YuE2 写歌
display_name_en: YuE2 Song Maker
category: creative
keywords:
  - 写歌
  - 音乐生成
  - YuE2
  - AI 作曲
  - 歌词
  - BGM
  - 人声合成
allowed-tools: [Read, Write, Edit, Bash]
---

# YuE2 写歌 · 从零到一首歌

把「我想要一首 XX 风格的歌」变成仓库里一个能听的 `.flac` 文件，中间每一环都有可验证的检查点。

**这个技能解决的核心问题**：YuE2 本身出歌很快（40 秒的歌约 30 秒生成），
但大多数人第一次跑出来的结果不能用——没有副歌、被截断、歌词被唱成奇怪的东西、
或者根本不知道自己听到的是成功还是失败。本技能把这些问题按「先拦住、再生成、后验收」排好。

## 适用场景

- 用户要**一首完整歌曲**（带人声），不是配乐片段、不是 MIDI、不是编曲建议
- 用户有歌词草稿或主题，需要谱曲、演唱、编配
- 视频/播客需要一首原创主题曲或 BGM
- 批量出多版候选，供人工挑

**不适用**：纯器乐氛围铺底（用 Suno/AceStep 更省事）、需要精确到小节的专业编曲、
实时演奏、需要已发行曲目的翻唱（涉及版权，先看 `@references/04-rights-and-release.md`）。

## 开工前必须确认的四件事

**不要跳过这一步直接生成。** 少问一句，返工一次就要多花几分钟 GPU 时间，
而且用户的预期和你理解的方向可能完全不同。

1. **歌有多长** —— 短视频 30~60 秒；完整单曲 120~180 秒；上限 900 秒
2. **什么语言和风格** —— 中文/英文/日文；流派 + 人声 + 配器 + BPM
3. **词是谁的** —— 用户提供 / 你来写（确认主题与情绪）
4. **要不要乐谱** —— 要 ABC 乐谱（可编辑、可回灌）还是只要音频

参数差异见下方「参数怎么填」。用户如果已经说清了，就别重复问。

## 工作流

### 阶段 1 · 环境自检（每次都做）

```bash
python scripts/doctor.py
```

必须看到 **阻断 0**。有阻断就按它给的 `→` 修，不要硬着头皮往下跑。
它检查：ComfyUI 连通性、显存余量、队列是否空闲、YuE2 节点是否存在、
节点签名是否匹配、模型是否装上、Python 依赖是否齐全。

> 如果用户走的是 **yue2.cpp** 而不是 ComfyUI，本技能的 `compose.py` 不适用（它走 ComfyUI API），
> 改为让用户在 WebUI 手动生成，然后只用 `verify_song.py` 验收。
> 两条路线的选择见 `@references/01-generation-pipeline.md`。

### 阶段 2 · 写 brief（唯一的输入文件）

复制模板到工作目录，填好：

```bash
cp templates/song-brief.example.json my-song-brief.json
```

只有一个文件、只有几个字段要改。完整字段说明见 `@references/05-prompt-cookbook.md`，
最省事的写法：

```json
{
  "title": "夜色温柔",
  "output": "out/night.flac",
  "style": "Mandarin Chinese city pop, warm female vocal, electric piano, synth bass, clean electric guitar, 96 BPM, nostalgic, intimate, night drive",
  "lyrics": "[Verse]\n路灯把影子拉得很长\n……\n[Chorus]\n趁夜色还温柔\n……",
  "seconds": 120,
  "seed": 42
}
```

**写 style 的铁律**：用逗号堆叠音乐指令，每个维度都写出来——
`语言, 流派, 人声, 配器, 情绪, BPM`。只写「悲伤的歌」这种形容词，
模型会给你一段没有骨架的糊音。

**写 lyrics 的铁律**：必须有段落标签（`[Verse]` / `[Chorus]` / `[Bridge]` / `[Outro]`）。
**没有标签 = 没有副歌**，这是最常见的失败原因。每行不超过 15 个汉字。
不要写「男声：」「旁白：」这类角色标注，YuE2 会把它们当歌词唱出来。

### 阶段 3 · 体检（不占 GPU）

```bash
python scripts/compose.py my-song-brief.json --dry-run
```

它会在提交前拦掉低级错误（缺段落标签、style 缺维度、歌词过长等），
并打印完整 API prompt。**有 P0 就改，别加 `--force` 绕过。**

### 阶段 4 · 生成

```bash
python scripts/compose.py my-song-brief.json
```

产出三个文件：
- `out/名字.flac` —— 48 kHz 立体声
- `out/名字.abc` —— ABC 乐谱，可读可改
- `out/名字.json` —— 复现清单（seed / 参数 / 完整提示词），下次同参数能再出一次

耗时参考（RTX 5060 Ti 16GB，INT8 权重）：40 秒的歌约 30 秒，2 分钟的歌约 70 秒。
第一次跑要额外加载模型（约 20 秒）。

**换成片时**：`--seconds 180` 只是上限，模型经常提前收尾（正常行为），
实际时长可能只有 100~150 秒。要精确时长，生成后再用 ffmpeg 裁，或做淡出。

### 阶段 5 · 客观验收（必做）

```bash
python scripts/verify_song.py out/名字.flac --expect 120
```

**你我都没有耳朵听音频，所以要靠可测量的指标。** 它会报：采样率、时长、峰值、
RMS、削波占比、静音占比、左右声道相关、高频滚降、分段起伏（看有没有副歌）。

判定规则见 `@references/02-acceptance-metrics.md`。要点：

| 指标 | 正常范围 | 越界说明什么 |
|---|---|---|
| 采样率 | 48000 | 不是 48k 说明管线接错了 |
| 峰值 | −3 ~ 0 dBFS | 触顶且削波 > 0.1% = 破音 |
| RMS | −25 ~ −10 dBFS | 太低=几乎无声；太高=压爆 |
| 静音占比 | < 20% | 大片静音=生成中断 |
| 左右相关 | < 0.99 | 0.99 以上=假立体声 |
| 高频滚降 | 11~18 kHz | < 8 kHz=高频被砍 |
| 分段起伏 | > 2 dB | 太小=全曲一条直线，没有副歌 |

**关键认知**：指标全绿 ≠ 好听。它只证明「这是一首结构完整、没有明显技术缺陷的歌」。
好不好听必须让用户自己听——**永远不要把指标通过说成「歌很好听」**。

### 阶段 6 · 按反馈返工

| 用户说 | 改什么 |
|---|---|
| 太短了 / 没唱完 | 加大 `seconds`；精简 style 和歌词（过长会挤占预算） |
| 没有副歌 / 一条直线 | 检查歌词有没有 `[Chorus]`；给副歌写得更短更重复 |
| 风格不对 | 加配器和流派关键词，减形容词 |
| 人声不像 | 明确写 `male vocal` / `female vocal` / `choir` |
| 节奏不对 | 显式写 BPM 数字 |
| 想微调不要大改 | **改 seed 保持其余不变**，一次只动一个变量 |

**对比实验的铁律**：每次只改一个变量，其余（尤其 seed）保持不变，否则你分不清是哪个改动起了作用。

## 参数怎么填

| 参数 | 建议 | 说明 |
|---|---|---|
| `seconds` | 短视频 30~60，单曲 120~180 | 上限 900；这是**上限**不是保证 |
| `mode` | `full` | `melody` 只出旋律（翻唱用），正常写歌用 `full` |
| `seed` | 先用固定值 42 | 固定 seed 才能做对比；想多版候选再换 |
| `use_abc` | `true` | 要乐谱就开；关掉更快但不可编辑 |
| `format` | `flac` | 无损；发平台可转 mp3 |
| `steps` / `cfg` | **不要改** | 32 步 / CFG 1.0 / `dpm_2` / `sgm_uniform` 是模型配方，改了掉质量 |

## 目录结构

```
yue2-song-maker/
├── SKILL.md                          # 本文件：工作流与铁律
├── settings.json                     # 服务器地址、默认权重、采样参数
├── scripts/
│   ├── lib_yue2.py                   # 共用：ComfyUI 客户端、prompt 构建、提示词体检
│   ├── doctor.py                     # 环境自检（先跑这个）
│   ├── compose.py                    # 出歌主流程
│   ├── verify_song.py                # 客观验收
│   └── pack.py                       # 打成可上传的 zip
├── templates/
│   └── song-brief.example.json       # brief 模板（唯一输入格式）
└── references/
    ├── 01-generation-pipeline.md     # 三条技术路线怎么选、管线每个节点的作用
    ├── 02-acceptance-metrics.md      # 验收指标的阈值怎么来的
    ├── 03-troubleshooting.md         # 报错对照表（含实测踩过的坑）
    ├── 04-rights-and-release.md      # 版权、发行、平台规则
    ├── 05-prompt-cookbook.md         # style / lyrics 怎么写（含可套用配方）
    └── 06-packaging.md               # 打包成可上传 zip 的规范与上传步骤
```

## 三条不能违反的原则

1. **先体检再生成。** 提示词错误在 GPU 上返工，成本是 30 秒到几分钟；在文本上改，成本是 10 秒。
2. **生成完必须验收。** 不听音频就交付，等于把技术缺陷转嫁给用户。
3. **不要替用户判断好不好听。** 你的职责是保证「技术上没有缺陷 + 结构完整」，
   审美由用户决定。报告时明确区分「我测到的」和「你需要自己听的」。

## 常见阻断与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| `连不上 ComfyUI` | 服务没起 / 端口不对 | 先跑 `doctor.py`；确认 ComfyUI 已启动 |
| `required_input_missing` | 节点版本变了 | 本脚本会自动从 `/object_info` 补默认值；仍报错说明后端改签名，看 `@references/03-troubleshooting.md` |
| `'xxx.safetensors' not in [...]` | 模型名写错或没装 | 从报错列表里选一个已装的 |
| 歌只有 30 秒 | 提示词太长挤占预算 | 精简 style/lyrics；或加大 `seconds` |
| 没有 ABC 乐谱 | ComfyUI 缺 `SaveText` 节点 | 音频不受影响；乐谱需手动在界面查看 |
| 中文乱码 | 终端是 GBK | 脚本已强制 UTF-8 输出；若仍乱码，`chcp 65001` |

更完整的问题排查见 `@references/03-troubleshooting.md`。
