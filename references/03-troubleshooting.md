# 问题排查：报错对照表

> 每条都是实际跑过、实际修过的。先看现象，再看原因，最后照处理做。

## 环境类

### `连不上 ComfyUI：http://127.0.0.1:8188`

**原因**：ComfyUI 没启动，或端口不是 8188，或地址配错。

**处理**：
1. 先跑 `python scripts/doctor.py`，它会明确告诉你是连不上还是别的
2. 确认 ComfyUI 已在跑：浏览器打开 `http://127.0.0.1:8188` 能看到界面
3. 端口不同就改 `settings.json` 的 `server` 字段
4. 也支持环境变量：`YUE2_SERVER=http://127.0.0.1:8190 python scripts/compose.py ...`

### `缺 YuE2GenerateMusic`（节点不存在）

**原因**：ComfyUI 版本低于 0.35.0，或该版本没编进 YuE2 支持。

**处理**：升级 ComfyUI 到 0.35.0+（推荐 0.37+）后重启。
升级后跑 `doctor.py` 确认节点签名是否仍然匹配。

### `显存 ... 空闲 xxxx MiB，偏紧`

**原因**：别的程序占着显卡（另一个 ComfyUI 任务、游戏、浏览器硬件加速）。

**处理**：关掉它们。参考需求量：INT8 约 7 GB、BF16 约 10 GB。
ComfyUI 自带模型卸载（`--lowvram`）可作最后手段，但会明显变慢。

### 终端里中文显示成乱码

**原因**：Windows 控制台默认 GBK 编码。

**处理**：本技能的脚本启动时都强制 UTF-8 输出（`use_utf8_stdio()`），
正常情况下不会再乱码。若外部工具仍乱码：`chcp 65001` 切终端代码页。

## 提交类

### `required_input_missing: penalty_window`（或 temperature / top_p 等）

**原因**：ComfyUI 把这些采样参数标成了 **required**，API 提交时必须全部出现。
手写 API prompt 时很容易漏。

**处理**：本技能的 `compose.py` 会自动从 `/object_info` 查询并补齐所有 required 默认值，
不需要你手动填。若仍报此错，说明后端签名变了——把 `/object_info` 里该节点的
`input.required` 贴出来，修改 `lib_yue2.py` 的 `defaults_for()`。

### `'xxx.safetensors' not in [...]`

**原因**：模型文件名写错，或该权重没装在当前 ComfyUI。

**处理**：从报错给出的列表里挑一个已装的，改 `settings.json` 的 `checkpoint`。
列表里没有任何 `yue2` 开头的，说明模型没装 —— 见 `@references/01-generation-pipeline.md` 第六节。

### `missing 1 required positional argument: 'format'`

**原因**：动态 combo 传值方式错了。`SaveAudioAdvanced.format` 和 `SaveText.format`
必须传**选项键字符串**（`"flac"` / `"txt"`），不能传 dict。

**处理**：本技能已处理。如果你自己写脚本，记住这条：传 `"flac"`，不传 `{"format": "flac"}`。
传 dict 会让该输入被**整体丢弃**，然后报这个极具误导性的错。

## 生成质量类

### 歌只有 30~40 秒，远短于 `seconds` 设置

**这是最常被误解的现象**：`seconds` 是**上限**，不是保证。模型写完结构会自己收尾，
提前结束是正常的结束符行为。

**但如果是被截断**，控制台会出现这两条之一：

| 日志 | 含义 | 处理 |
|---|---|---|
| `budget reduced to ... tokens` | 提示词太长挤占了歌曲预算 | 精简 style / lyrics |
| `reached its token budget before the end token` | 歌在预算耗尽时被截断 | 加大 `seconds`，或精简提示词 |

**处理顺序**：
1. 先确认是不是正常收尾（`verify_song.py` 看结构起伏，有起伏就是正常完结）
2. 真要更长：加大 `seconds`，同时把 style 压到一两句话、歌词每行不超过 15 字
3. 要精确时长：生成后用 ffmpeg 裁到目标长度，末尾加淡出

### 没有副歌 / 全曲一条直线

**原因**：歌词里缺 `[Chorus]` 标签，或副歌写得太长不够重复。

**处理**：
- 检查歌词必须有 `[Verse]` + `[Chorus]`
- 副歌写短、写重复（4 句以内，最好有一句重复）
- `verify_song.py` 的"分段起伏"低于 2 dB 就是在提示这个问题

### 歌词被唱成了奇怪的东西

**常见原因**：

| 现象 | 原因 | 处理 |
|---|---|---|
| 唱出"男声：""旁白：" | 歌词里写了角色标注 | 删掉所有非歌词文本 |
| 唱出括号里的内容 | 括号内容被当歌词 | 说明性文字用 `[段落标签]`，不要用普通括号 |
| 每行太长听不清 | 一行字数过多 | 每行 ≤ 15 个汉字 |
| 中英混唱混乱 | 语言没在 style 里写明 | style 开头写清 `Mandarin Chinese` / `English` |

### 风格不对，听起来像别的东西

**原因**：style 里形容词太多、音乐指令太少。

**处理**：按 `语言, 流派, 人声, 配器, 情绪, BPM` 六个维度重写，
每个维度用具体名词而不是抽象形容词。配方见 `@references/05-prompt-cookbook.md`。

## 产物类

### 没有 `.abc` 乐谱文件

**原因**：`YuE2GenerateABC` 的 `output_node` 是 **False**，输出默认不返回；
本技能靠额外挂一个 `SaveText` 节点来取它。你的 ComfyUI 若没有 `SaveText` 节点，就拿不到。

**处理**：音频不受影响。要乐谱就在 ComfyUI 界面里查看，
或安装 ComfyUI 核心的 `SaveText` 节点（0.3x 版本已内置）。

### 跑完了但没有任何音频输出

**原因**：管线末端没连输出节点，或连线断了。

**处理**：确认末端是 `SaveAudioAdvanced`（或 `PreviewAudio`）。
本技能的 `compose.py` 已固定接好，正常不会出现。

### 输出文件已存在，拒绝覆盖

**原因**：防止误删之前的成果。

**处理**：改 brief 里的 `output`，或加 `--force`。

## 沙箱/权限类（Windows + 受限环境）

### `SSL connect error ... SEC_E_NO_CREDENTIALS`

**原因**：在受限沙箱里访问 HTTPS，schannel 取不到凭据。
**和音乐生成无关**，只影响联网操作（比如下载模型）。

**处理**：下载模型时用普通终端（非沙箱），或走本地内容代理。

### 原生命令输出捕获失败 `StandardOutputEncoding`

**原因**：沙箱不允许把原生命令输出捕获进变量或管道。

**处理**：`& exe > out.txt 2>&1` 再读文件，不要用 `$x = & exe` 或 `| Select-Object`。
本技能的 Python 脚本内部用自己的 HTTP 客户端，不受此限制。

## 还没解决时怎么办

按这个顺序收集信息，能大幅提高定位速度：

1. `python scripts/doctor.py --json` 的完整输出
2. `python scripts/compose.py brief.json --dry-run` 打印的 API prompt
3. ComfyUI 报错原文（含 node_errors 里的 `details` 字段）
4. `verify_song.py --json` 的完整指标
