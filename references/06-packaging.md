# 打包与上传：技能 zip 包怎么做

> 内容依据 WorkBuddy 开放平台（open.workbuddy.cn）的技能上传规范，
> 以及本机 marketplace 里真实安装的技能包结构。

## 一、最容易搞混的一件事：技能 ≠ 专家

| | **技能（Skill）** | **专家（Expert）** |
|---|---|---|
| 上传包形态 | **技能目录** | **插件（plugin）** |
| 顶层结构 | `<技能名>/SKILL.md` + `references/` + `scripts/` | `<名字>/.codebuddy-plugin/plugin.json` + `agents/` |
| 清单文件 | **不需要** | **必须有** `plugin.json` |
| 分类字段 | frontmatter 的 `category`（字符串） | `categoryId`（数字枚举） |
| 装到本机 | `~/.workbuddy/skills/` | `plugins/marketplaces/my-experts/plugins/` |

**一句话：技能传目录，专家传插件。**

上传时最常见的两个报错，正好对应把两者搞混：

| 报错 | 说明你传错了什么 |
|---|---|
| **压缩包缺少 SKILL.md 文件** | 把技能按插件形态打了（SKILL.md 被埋在 `skills/<名字>/` 下） |
| 压缩包缺少 `.codebuddy-plugin/plugin.json` | 把技能目录包当专家包传了 |

**技能没有"插件形态的上传包"。** 不要给技能合成 `plugin.json`，
也不要套 `skills/` 子目录——那只会给自己制造第一个报错。

## 二、技能包的正确结构

```
yue2-song-maker.zip
└── yue2-song-maker/            ← 顶层就是这个技能目录
    ├── SKILL.md                 ← ★ 必须，且必须在这一层
    ├── settings.json
    ├── scripts/
    │   ├── lib_yue2.py
    │   ├── doctor.py
    │   ├── compose.py
    │   ├── verify_song.py
    │   └── pack.py
    ├── templates/
    │   └── song-brief.example.json
    └── references/
        ├── 01-generation-pipeline.md
        ├── 02-acceptance-metrics.md
        ├── 03-troubleshooting.md
        ├── 04-rights-and-release.md
        └── 05-prompt-cookbook.md
```

### 子目录约定

| 目录 | 用途 | 怎么被用到 |
|---|---|---|
| `references/` | 参考资料 | SKILL.md 里用 `@references/xxx.md` 引用，AI 按需读取 |
| `scripts/` | 可执行脚本 | SKILL.md 里声明调用命令，AI 通过 Bash 执行 |
| `templates/` | 模板文件 | 用户复制后填写 |

## 三、SKILL.md 的 frontmatter

必填 5 项（缺任何一项，平台会报「必填字段缺失」）：

```yaml
---
name: yue2-song-maker
description: 干什么 + 什么时候触发（写给模型看，决定是否自动调用）
description_zh: 简短中文介绍
description_en: 简短英文介绍
version: 1.0.0
author: 合作方名称
---
```

可选的展示与行为字段：

| 字段 | 作用 |
|---|---|
| `display_name` / `display_name_en` | 菜单里显示的名字 |
| `category` | 分类（字符串） |
| `keywords` | 关键词列表 |
| `allowed-tools` | 工具白名单，如 `[Read, Write, Edit, Bash]` |
| `disable-model-invocation` | `true` 则只能用户手动调用，AI 不自动触发 |
| `user-invocable` | `false` 则不在菜单显示，仅供 AI 内部使用 |

### description 怎么写（决定技能会不会被自动调用）

```
description: 从零生成一首带人声的完整歌曲。当用户想「写一首歌」「生成音乐」
「给视频配 BGM」，或提到 YuE2、AI 写歌、歌词配曲时触发。
```

三要素：**做什么 + 什么条件下用 + 触发词**。
写得宽泛会导致过度触发，写得含糊会导致该用的时候不用。

### YAML 的两条硬规则

1. **冒号后面必须有空格**：`name: xxx` 对，`name:xxx` 会解析失败
2. **不能用 Tab 缩进**，必须用空格

## 四、哪些东西不进包

| 排除项 | 原因 |
|---|---|
| `__pycache__/`、`*.pyc` | 运行时产物 |
| `.git/`、`.gitignore`、`.gitattributes` | 仓库元数据 |
| `README.md`、`LICENSE` | 给开发者看的，不是技能的一部分 |
| `icons/` | **图标是上架表单里单独交的字段**，不随 zip 上传 |
| `dist/`、`out/`、`.tmp/` | 打包和运行产物 |

`scripts/pack.py` 已内置这份排除清单，不用手动挑。

**技能图标规格**（上架时单独提交）：512×512，PNG 或 JPG，≤ 500 KB。

## 五、打包

```bash
# 体检 + 打包（输出 dist/yue2-song-maker.zip）
python scripts/pack.py

# 只体检
python scripts/pack.py --check

# 看会打进哪些文件
python scripts/pack.py --dry-run

# 指定输出目录
python scripts/pack.py --out /path/to/dist
```

`pack.py` 做三件事：

1. **体检** —— 检查 SKILL.md 位置、5 个必填字段、引用的 references 是否存在、
   Python 脚本能否编译、有没有硬编码个人路径
2. **打包** —— 按排除清单收集文件，以 `<技能名>/...` 为 arcname 写入 zip
3. **回读校验** —— 重新打开 zip 确认顶层只有技能目录、`SKILL.md` 在第一层、
   没混入 `.git/` 和 `__pycache__`、没有误加 `plugin.json`

## 六、上传

1. 打开 WorkBuddy 客户端 → 左侧「技能」（部分版本叫「专家·技能·连接器」）
2. 点「添加技能」→「上传技能」
3. 把 `dist/yue2-song-maker.zip` 拖进弹窗
4. 客户端会校验包内是否有合法的 `SKILL.md`，通过后点允许
5. **新开一个对话**（技能在启动时扫描，旧对话不加载）

### 本机直接安装（开发时更快）

也可以不解压 zip，直接把技能目录放进去：

```
%USERPROFILE%\.workbuddy\skills\yue2-song-maker\SKILL.md
```

改完代码只要重启客户端 / 开新对话就生效，不用反复打包。

### 自检：技能目录层级对不对

```powershell
Get-ChildItem "$env:USERPROFILE\.workbuddy\skills" -Directory | ForEach-Object {
  $s = Join-Path $_.FullName "SKILL.md"
  if (Test-Path $s) { Write-Host "OK   $($_.Name)" }
  else { Write-Host "FAIL $($_.Name)  <- 第一层没有 SKILL.md，多半多套了一层" }
}
```

判据很简单：**从技能文件夹往里看，第一层就应该看到 `SKILL.md`。**
如果第一层还是文件夹，就是套多了。

## 七、验证生效

不能只看"装上了"，要验证它真的被调用：

1. **新开对话**（这一步不能省）
2. 用触发词发起请求，例如「帮我写一首中文 city pop 的歌」
3. 观察输出是否**遵循 SKILL.md 定义的工作流**：
   - 是否先做环境自检
   - 是否先澄清需求（时长/风格/语言）
   - 是否先体检提示词再生成
   - 是否用 `verify_song.py` 做了客观验收
4. 如果只给了泛泛的回答、没有按流程走，说明技能没被调用

### 没被调用时怎么办

| 现象 | 处理 |
|---|---|
| 菜单里看不到 | 检查目录层级（上面那个自检脚本）；确认重启了客户端 |
| 看到了但不自动触发 | `description` 的触发词不够明显，或该技能设了 `disable-model-invocation` |
| 过度触发 | `description` 太宽泛，收窄触发条件 |
| 报 YAML 解析错 | 检查冒号后有没有空格、有没有用 Tab 缩进 |

## 八、升级与版本

**改了内容但没升 `version`，已装的人不会看到更新。**

每次分发前：
1. 改 `SKILL.md` 的 `version`
2. 重新跑 `python scripts/pack.py`
3. 上传新 zip

缓存键的优先级是 `plugin.json.version` → marketplace 条目版本 → Git commit SHA。
技能没有 plugin.json，所以**以 SKILL.md 的 frontmatter version 为准**。

## 九、这份技能包对应的规范核对

| 规范要求 | 本包的处理 |
|---|---|
| 顶层 `<技能名>/SKILL.md` | ✅ `pack.py` 写入 arcname 时带目录名，并回读校验 |
| 5 个必填 frontmatter 字段 | ✅ `audit()` 逐项检查，缺失即 P0 |
| 不套 `skills/` 子目录 | ✅ 结构校验会拦 |
| 不合成 plugin.json | ✅ 校验包里不含 `.codebuddy-plugin` |
| 排除 `__pycache__` / `.git` | ✅ 排除清单 + 回读校验 |
| 图标不进包 | ✅ `icons/` 在排除目录里 |
| 引用的 references 存在 | ✅ `audit()` 正则扫 `@references/...` 并检查文件 |
