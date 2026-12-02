# 生成管线：三条路线怎么选，每个节点在干什么

> 本文的技术数据来自本机实测（RTX 5060 Ti 16GB / ComfyUI 0.37.0），
> 不是照抄官方文档的推荐值。

## 一、先选路线

| 路线 | 是什么 | 16GB 显存 | 速度 | 适合 |
|---|---|---|---|---|
| **A. ComfyUI 原生节点** | ComfyUI 内置 `YuE2GenerateMusic` 等节点 | ✅ 实测峰值 6.9 GB | 40 秒歌 ≈ 30 秒 | **首选**，本技能默认 |
| **B. yue2.cpp（GGUF）** | C++ 实现，自带 WebUI，有 Windows 预编译版 | ✅ 全上下文 5.8 GB | 略慢 | 没有 ComfyUI、或要极低占用 |
| **C. 官方 `yue2-infer`** | 官方 PyTorch 包 | ⚠️ 峰值 11–14 GB | 基准 | Windows 有阻断性 Bug，见下 |
| **D. 云端** | 官方在线 Demo / 租卡 | — | — | 先验证效果再决定要不要本地部署 |

### 路线 C 的 Windows 坑（别踩）

官方 PyTorch wheel 在 Windows 上**没有编译 FlashAttention 内核**，但算子 schema 还在，
`auto` 后端会误选 flash 分支，第一次 CUDA Graph 捕获就崩：

```
RuntimeError: USE_FLASH_ATTENTION was not enabled for build.
```

修复 PR 长期未合并。**Windows 想跑路线 C 只能自己打补丁或走 WSL2**，不值得。

### 本技能与路线 B 的关系

`compose.py` 走的是 ComfyUI HTTP API，只适配路线 A。
走 yue2.cpp 时：在 WebUI 手动生成 → 拿到音频 → **只用 `verify_song.py` 验收**。
验收逻辑与路线无关，一样成立。

## 二、管线：8 个节点串起来在做什么

```
CheckpointLoaderSimple ──┬── MODEL ──────→ KSampler.model
                         ├── CLIP ───────→ YuE2GenerateABC / YuE2GenerateMusic
                         └── VAE ────────→ VAEDecodeAudio.vae
                                               ↑
YuE2GenerateABC (style+lyrics) ── abc ──→ YuE2GenerateMusic ──┬─ conditioning → KSampler.positive
                                                              └─ seconds ─────→ EmptyYuE2LatentAudio
ConditioningZeroOut ←── Music.conditioning ──→ KSampler.negative
KSampler (32步/CFG1/dpm_2/sgm_uniform) ──→ VAEDecodeAudio ──→ SaveAudioAdvanced
```

### 每个节点的实际作用

| 节点 | 干什么 | 耗时占比（实测） |
|---|---|---|
| `CheckpointLoaderSimple` | 一个文件内含 model + text encoder + vae 三段 | 首次加载约 20 s，之后走缓存 |
| `YuE2GenerateABC` | 先规划出可编辑的 ABC 乐谱（调式、拍号、和弦走向） | 约 20%（13.3 s / 67 s） |
| `YuE2GenerateMusic` | 自回归生成语义 token（这是**最慢**的一段） | 约 43%（28.7 s） |
| `EmptyYuE2LatentAudio` | 按 Music 输出的实际秒数建空 latent | 瞬时 |
| `KSampler` | 32 步 flow matching 去噪 | 约 22%（14.5 s） |
| `VAEDecodeAudio` | 声码器解码成 48 kHz 波形 | 约 2%（1.1 s） |

### 为什么 KSampler 参数不能动

`32 步 / CFG 1.0 / dpm_2 / sgm_uniform` 不是随便挑的默认值，而是 **flow matching 模型配方的一部分**。
CFG 调到 3~7（图像模型的习惯）会让音频直接崩掉；步数减半会明显糊。
这两个值写死在 `settings.json` 里，就是为了防止有人「优化」它。

## 三、一个关键的实现细节：ABC 乐谱默认拿不到

`YuE2GenerateABC` 的 `output_node` 是 **False**。这意味着：

- 它的输出**不会**出现在 `/history` 的 `outputs` 里
- 只用 API 调用时，你拿不到乐谱，即使它明明生成了

本技能的解法：额外挂一个 `SaveText` 节点（`output_node: true`）把 abc 存成文件再下载。
如果你的 ComfyUI 没有 `SaveText`，`compose.py` 会跳过这一步并提示，
音频不受影响。

## 四、两个必须知道的"参数会消失"的坑

### 坑 1：required 输入必须全部出现

`YuE2GenerateABC` / `YuE2GenerateMusic` 把 `temperature` / `top_p` / `top_k` /
`repetition_penalty` / `max_abc_tokens` / `penalty_window` 全标成了 **required**。
API 提交时少一个就直接 400：

```
required_input_missing: penalty_window
```

**所以脚本不能手抄一份参数清单**——节点版本一变就失效。
本技能的做法是向 `/object_info` 现场查询，把 required 字段的默认值全部铺上，
再用明确指定的值覆盖。这样既不会漏，也不会被静默丢弃。

### 坑 2：动态 combo 必须传选项键字符串

`SaveAudioAdvanced.format` 类型是 `COMFY_DYNAMICCOMBO_V3`，Python 侧签名写成
`execute(..., format: dict)`，**看着该传 `{"format": "flac"}`，实际必须传 `"flac"`**。

传 dict 时 `_expand_schema_for_dynamic` 匹配不到 `option["key"]`，
该输入会被**整体丢弃**，然后报一个极具误导性的错：

```
SaveAudioAdvanced.execute() missing 1 required positional argument: 'format'
```

`SaveText.format` 同理（传 `"txt"`）。

> 在 ComfyUI 界面里手点 Queue **不会**遇到这两个坑——那是前端替你干的活。
> 它们只在脚本调 API 时成立。

## 五、显存与性能实测

| 项目 | INT8 ConvRot | BF16 |
|---|---|---|
| 权重文件 | 3.69 GB | 7.26 GB |
| 显存峰值 | **6902 MiB** | **9876 MiB** |
| 40~120 秒歌耗时 | 快 | 慢 14~35% |

**16 GB 卡完全够用，而且很宽裕**——官方"推荐 24 GB"在这条路线上不成立，
因为 ComfyUI 用动态显存加载（权重按需流式加载，不是全部常驻），
而且跑完会自动卸载回基线（1.5 GB）。

**怎么选**：
- 日常试词、试风格、批量出草稿 → **INT8**（更快，显存减半）
- 定稿、要论文级音质 → **BF16**（既然装得下，就不必在成品上省）

> 同 seed **不等于**同一首歌。INT8 和 BF16 的 ABC 骨架一致，但精度差异会让采样轨迹分叉，
> 结束符落在不同位置，长度会不一样。不要拿两份做严格双盲对比。

## 六、权重从哪来

魔搭社区 `Comfy-Org/Yue2`（与 HuggingFace 字节级一致，国内快）：

- <https://www.modelscope.cn/models/Comfy-Org/Yue2>

```powershell
# 先清代理，否则绕代理走会明显变慢（直连实测约 35 MB/s）
$env:HTTP_PROXY=$null; $env:HTTPS_PROXY=$null; $env:ALL_PROXY=$null

modelscope download Comfy-Org/Yue2 `
  checkpoints/yue2_3b_int8_convrot.safetensors `
  --local-dir "G:\ComfyUI\ComfyUI\models"
```

放到 `ComfyUI/models/checkpoints/` 下，重启 ComfyUI 即可。
