# 提示词配方：style 和 lyrics 怎么写

> 这一页是**可套用的模板库**。照抄改词就能用，不用从零想。

## 一、style 的六个维度

YuE2 的 style 是一串用逗号分隔的**音乐指令**，不是自然语言描述。
六个维度都写到的效果，明显好过只写情绪词。

```
语言, 流派, 人声, 配器, 情绪, BPM
```

### 维度 1 · 语言（放最前面）

| 写法 | 效果 |
|---|---|
| `Mandarin Chinese` | 普通话 |
| `Cantonese` | 粤语 |
| `English` | 英语 |
| `Japanese` | 日语 |
| （不写） | 模型自己猜，常常猜错 |

### 维度 2 · 流派

常用且区分度高的：

```
city pop · folk · indie rock · dream pop · synthwave · lo-fi hip hop
cinematic · orchestral · bossa nova · R&B · jazz ballad · punk rock
ambient · Chinese traditional · guofeng · mandopop · gospel · blues
```

### 维度 3 · 人声

| 写法 | 效果 |
|---|---|
| `warm female vocal` | 温暖女声 |
| `low male voice` | 低男声 |
| `female vocal humming` | 女声哼鸣（不带词） |
| `choir` | 合唱 |
| `instrumental` / `no vocals` | 纯器乐（**注意：YuE2 是唱歌模型，纯器乐效果一般**） |
| `whispered vocal` | 气声 |

### 维度 4 · 配器（越具体越好）

```
electric piano · synth bass · clean electric guitar · acoustic guitar
grand piano · cello · violin · strings · brass · flute · saxophone
guqin · xiao · erhu · taiko · drum kit · 808 · soft pads · organ
```

### 维度 5 · 情绪 / 气质

```
nostalgic · intimate · dreamy · melancholy · uplifting · solemn
restrained · cinematic · warm · dark · hopeful · bittersweet
```

### 维度 6 · BPM（写数字）

```
60 BPM（慢，叙事） · 72 BPM（中慢，抒情） · 96 BPM（中速，流行）
120 BPM（舞曲/流行） · 140 BPM（快，摇滚/电子）
```

### 附加修饰（可选，但很有用）

```
subtle reverb · dry mix · wide stereo · no drums · sparse arrangement
building tension then release · lo-fi texture · analog warmth
```

## 二、现成配方（改词即用）

### 中文 city pop（夜色 / 都市 / 怀旧）

```
Mandarin Chinese city pop, warm female vocal, electric piano, synth bass,
clean electric guitar, 96 BPM, nostalgic, intimate, night drive, subtle reverb
```

### 中文民谣（叙事 / 克制）

```
Mandarin Chinese folk, soft male vocal, acoustic guitar, light percussion,
78 BPM, storytelling, restrained, warm, close-mic, minimal arrangement
```

### 国风（古琴 / 箫）

```
Chinese traditional, guqin and xiao flute, sparse, meditative, 60 BPM,
minor pentatonic, no drums, intimate, ancient Chinese scholar, subtle reverb
```

### 国风 + 电影感（情绪托底）

```
Chinese traditional meets cinematic strings, guqin, cello, bowed strings,
68 BPM, minor key, emotional, restrained, film score, no percussion
```

### 空灵氛围（拉远镜头 / 留白）

```
ethereal ambient, female vocal humming, soft pads, piano, 55 BPM, modal,
spacious, contemplative, reverb heavy, no drums
```

### 低沉史诗（历史 / 厚重）

```
slow cinematic, low male voice, taiko drum heartbeat, guqin, dark strings,
72 BPM, solemn, historical, building tension then release
```

### 英文独立流行

```
English indie pop, bright female vocal, jangly electric guitar, driving bass,
live drums, 118 BPM, uplifting, youthful, anthemic chorus, wide stereo
```

### 英文抒情慢板

```
English piano ballad, intimate male vocal, grand piano, soft strings,
66 BPM, bittersweet, cinematic, building from sparse to full, emotional
```

## 三、lyrics 的写法

### 唯一铁律：必须有段落标签

```
[Intro]
[Verse]
[Pre-Chorus]
[Chorus]
[Bridge]
[Outro]
[Instrumental]
[Hook]
```

**没有标签 = 没有结构 = 没有副歌。** 这是最常见的失败原因。

### 标准结构模板

```
[Intro]

[Verse]
第一段主歌第一句
第二句
第三句
第四句

[Chorus]
副歌第一句
第二句
第三句
第四句

[Verse]
第二段主歌第一句
……

[Chorus]
（与第一段副歌完全相同）

[Bridge]
桥段一到两句，情绪转折

[Chorus]
（再来一遍）

[Outro]
尾句，最好是副歌的一句或一个意象
```

### 字数控制

| 位置 | 建议 |
|---|---|
| 每行 | ≤ 15 个汉字（英文 ≤ 10 词） |
| 每段 | 4 行 |
| 副歌 | 4 行以内，最好有一句重复 |
| 总行数 | 60 秒歌约 8~12 行；120 秒约 16~24 行 |

**歌词越长，歌曲可用的生成预算越少**，歌会变短甚至被截断。

### 不要写的东西

| 不要写 | 原因 |
|---|---|
| `男声：` `旁白：` `合唱：` | 会被当歌词唱出来 |
| `（第一段）` `（重复）` | 普通括号内容也会被唱 |
| 大段说明文字 | 挤占预算 |
| 每行超过 15 字 | 给不出好旋律 |

**只有一个例外**：`[方括号]` 的段落标签是安全的，模型认这个。

## 四、常见需求怎么翻译成参数

| 用户说 | style 里加什么 | 其他 |
|---|---|---|
| 「温暖一点」 | `warm`, `intimate`, `analog warmth` | — |
| 「悲伤一点」 | `melancholy`, `minor key`, 降 BPM | — |
| 「有力量一点」 | `anthemic`, `driving`, `full arrangement` | 副歌加重复句 |
| 「安静一点」 | `sparse arrangement`, `no drums`, 降 BPM | 时长压到 60s |
| 「像某年代的歌」 | 写具体年代流派：`80s synthwave` / `90s R&B` | — |
| 「要有记忆点」 | `catchy hook`, `singalong chorus` | 副歌写成 2 句重复 |
| 「给人声留空间」 | `minimal arrangement`, `close-mic vocal` | — |
| 「做片尾曲」 | `cinematic`, `building tension then release` | 加 `[Outro]` |

## 五、做对比实验的方法

想找出最好的版本，**一次只改一个变量**：

```
第 1 轮：seed=42，其他不变          ← 基准
第 2 轮：seed=42，只改 BPM 96→80     ← 比"速度"
第 3 轮：seed=42，只改人声 male→female  ← 比"人声"
第 4 轮：seed 换 1001/1002/1003      ← 最后才挑 seed
```

**seed 是最后才动的变量。** 先定风格和人声，最后用不同 seed 出几版挑最好的。
反过来做（先换 seed）会让你分不清是风格起效还是运气好。

## 六、写不出来时的兜底

如果用户只给了模糊需求（"随便来一首好听的"），不要直接生成。按这个顺序缩小范围：

1. 用途是什么？（视频 BGM / 独立单曲 / 礼物 / 演示）
2. 什么语言？
3. 快歌还是慢歌？
4. 有没有参考的歌手/歌曲风格？（用它来反推流派和配器，但**不要直接写歌手名**——
   模型不理解具体艺人，写了也无效，还可能涉及风格模仿争议）
5. 有没有想表达的主题？（用来写歌词）

五个问题问完，基本就能填出完整的 style 和 lyrics 了。
