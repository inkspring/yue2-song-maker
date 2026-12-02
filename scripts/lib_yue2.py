"""YuE2 出歌链路共用库：配置解析、ComfyUI 客户端、提示词校验。

只用 Python 标准库，不装任何第三方包也能跑（verify_song.py 才需要 numpy/soundfile）。

设计约束（都是实测踩出来的，见 @references/01-generation-pipeline.md）：
- workflow 里 YuE2 三个节点的输入名随 ComfyUI 版本可能变，所以这里不硬编码，
  而是**向 /object_info 现场取**，再按名字过滤出该节点支持的输入。
- SaveAudioAdvanced.format 是动态 combo，必须传选项键字符串（"flac"），不能传 dict。
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_SERVER = os.environ.get("YUE2_SERVER", "http://127.0.0.1:8188")


def use_utf8_stdio() -> None:
    """Windows 控制台默认 GBK，直接 print 中文/符号会 UnicodeEncodeError。

    所有脚本第一件事就调它（见 @references/03-troubleshooting.md）。
    用 errors="replace" 兜底：即使终端仍是 GBK，也只会显示成 ?，不会崩。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

# 段落标签：YuE2 靠这些标签切分歌曲结构，写错就等于没有结构
SECTION_TAGS = ("[Intro]", "[Verse]", "[Pre-Chorus]", "[Chorus]",
                "[Bridge]", "[Outro]", "[Instrumental]", "[Hook]")

# Style 里必须有"音乐指令"，只写形容词会得到没有骨架的糊音。
# 用关键词组判断，而不是要求用户写出 "genre" 这种字面词。
STYLE_HINTS = {
    "配器": ("piano", "guitar", "bass", "drum", "synth", "strings", "cello", "violin",
             "flute", "xiao", "guqin", "sax", "trumpet", "pad", "organ", "percussion",
             "钢琴", "吉他", "贝斯", "鼓", "合成器", "弦乐", "大提琴", "小提琴", "笛",
             "箫", "古琴", "萨克斯", "小号", "铺底", "打击乐", "太鼓"),
    "人声": ("vocal", "voice", "singer", "choir", "humming", "instrumental", "rap",
             "male", "female", "男声", "女声", "人声", "唱", "哼鸣", "器乐", "纯音乐",
             "合唱", "说唱"),
    "情绪/气质": ("mood", "emotional", "nostalgic", "warm", "dark", "bright", "melancholy",
                  "epic", "calm", "intimate", "dreamy", "solemn", "温柔", "怀旧", "温暖",
                  "忧伤", "史诗", "平静", "亲密", "梦幻", "庄严", "克制"),
}


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------
def load_settings(path: str | Path | None) -> dict:
    """读 settings.json；缺字段用默认值补齐，不因为少写一个键就崩。"""
    defaults = {
        "server": DEFAULT_SERVER,
        "checkpoint": "yue2_3b_int8_convrot.safetensors",
        "comfy_output_dir": "",
        "timeout": 2400,
        "steps": 32,
        "cfg": 1.0,
        "sampler": "dpm_2",
        "scheduler": "sgm_uniform",
    }
    if path:
        p = Path(path)
        if not p.is_absolute():
            p = Path(__file__).resolve().parent.parent / p
        if p.exists():
            defaults.update(json.loads(p.read_text(encoding="utf-8")))
    env_server = os.environ.get("YUE2_SERVER")
    if env_server:
        defaults["server"] = env_server
    return defaults


def load_brief(path: str | Path) -> dict:
    """读 *-brief.json（一首歌的输入）。缺必填字段直接报错，别等到 GPU 跑一半才失败。"""
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"找不到 brief 文件：{p}")
    brief = json.loads(p.read_text(encoding="utf-8"))
    for key in ("style", "lyrics"):
        if not (brief.get(key) or "").strip():
            raise SystemExit(f"brief 缺少必填字段 `{key}`：{p}")
    brief.setdefault("title", p.stem.replace("-brief", ""))
    brief.setdefault("seconds", 120)
    brief.setdefault("mode", "full")
    brief.setdefault("seed", 0)
    brief.setdefault("use_abc", True)
    return brief


# --------------------------------------------------------------------------
# 提示词就地校验（不联网，先在这里拦住低级错误）
# --------------------------------------------------------------------------
def lint_brief(brief: dict) -> list[tuple[str, str]]:
    """返回 [(级别, 说明)]，级别 P0=必须改，P1=建议改。空列表=没问题。"""
    issues: list[tuple[str, str]] = []
    style = brief.get("style", "")
    lyrics = brief.get("lyrics", "")
    seconds = float(brief.get("seconds", 120))

    # ---- style ----
    low = style.lower()
    missing = [name for name, hints in STYLE_HINTS.items()
               if not any(h in low for h in hints)]
    has_bpm = any(ch.isdigit() for ch in style)
    if missing:
        issues.append(("P1", f"style 里看不出这几维：{', '.join(missing)}。"
                              "建议写成「语言, 流派, 人声, 配器, 情绪, BPM」的堆叠，"
                              "缺维度时模型只能瞎猜。"))
    if not has_bpm:
        issues.append(("P1", "style 里没有 BPM 数字。没有速度提示时节奏容易飘。"))
    if len(style) > 800:
        issues.append(("P1", f"style 长 {len(style)} 字符，超过 800 会挤占歌曲的 token 预算，"
                             "歌会被截短。精简到一两句话。"))

    # ---- lyrics ----
    if not any(tag.lower() in lyrics.lower() for tag in SECTION_TAGS):
        issues.append(("P0", "lyrics 里没有任何段落标签（[Verse]/[Chorus] 等）。"
                             "YuE2 靠标签决定结构，没有标签会得到一条没有副歌的直线。"))
    if "：" in lyrics or ":" in lyrics:
        issues.append(("P1", "lyrics 里出现了冒号。若是「男声：」这类角色标注，请删掉——"
                             "YuE2 会把它们当歌词唱出来。"))
    lines = [l for l in lyrics.splitlines() if l.strip() and not l.strip().startswith("[")]
    if not lines:
        issues.append(("P0", "lyrics 只有段落标签，没有一行歌词。"))
    long_lines = [l for l in lines if len(l.strip()) > 40]
    if long_lines:
        issues.append(("P1", f"有 {len(long_lines)} 行歌词超过 40 字符，一行太长会给不出好旋律。"
                             "建议每行不超过 15 个汉字。"))

    # ---- 时长 ----
    if seconds > 900:
        issues.append(("P0", f"seconds={seconds} 超过上限 900，节点会拒绝执行。"))
    if seconds < 30:
        issues.append(("P1", f"seconds={seconds} 太短，YuE2 连前奏都铺不完，"
                             "建议至少 60 秒。"))

    # ---- 结构 ----
    if any(tag.lower() in lyrics.lower() for tag in ("[verse]",)) and \
            not any(tag.lower() in lyrics.lower() for tag in ("[chorus]", "[hook]")):
        issues.append(("P1", "有主歌但没有副歌标签。加一段 [Chorus] 才会有记忆点。"))

    return issues


def print_lint(issues: list[tuple[str, str]]) -> bool:
    """打印体检结果，返回是否可以继续（有 P0 就不能继续）。"""
    if not issues:
        print("  ✓ 提示词体检通过")
        return True
    ok = True
    for level, msg in issues:
        mark = "✗" if level == "P0" else "!"
        print(f"  {mark} [{level}] {msg}")
        if level == "P0":
            ok = False
    return ok


# --------------------------------------------------------------------------
# ComfyUI 客户端（标准库实现）
# --------------------------------------------------------------------------
class Comfy:
    def __init__(self, server: str = DEFAULT_SERVER, timeout: int = 30):
        self.server = server.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, timeout: int | None = None) -> dict:
        url = f"{self.server}{path}"
        with urllib.request.urlopen(url, timeout=timeout or self.timeout) as r:
            return json.load(r)

    def _post(self, path: str, payload: dict, timeout: int | None = None) -> dict:
        req = urllib.request.Request(
            f"{self.server}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
            return json.load(r)

    # ---- 探测 ----
    def alive(self) -> bool:
        try:
            self._get("/system_stats", timeout=5)
            return True
        except Exception:
            return False

    def stats(self) -> dict:
        return self._get("/system_stats")

    def object_info(self) -> dict:
        return self._get("/object_info", timeout=60)

    @staticmethod
    def node_inputs(class_type: str, info: dict) -> set[str]:
        """某节点当前版本支持的输入名集合（含 required + optional）。"""
        spec = info.get(class_type)
        if not spec:
            return set()
        names: set[str] = set()
        for bucket in ("required", "optional"):
            names.update((spec.get("input") or {}).get(bucket, {}) or {})
        return names

    # ---- 提交与轮询 ----
    def submit(self, prompt: dict, client_id: str) -> tuple[str, dict]:
        """提交 prompt。400 时把节点级错误翻译成人话，而不是抛一个裸 HTTPError。"""
        try:
            resp = self._post("/prompt", {"prompt": prompt, "client_id": client_id})
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            try:
                detail = json.loads(body)
            except json.JSONDecodeError:
                raise RuntimeError(f"提交失败 HTTP {exc.code}:\n{body[:1500]}") from None
            raise RuntimeError(format_node_errors(detail)) from None
        return resp["prompt_id"], resp

    def wait(self, prompt_id: str, timeout: float, on_tick=None) -> dict:
        started = time.time()
        last_note = 0.0
        while time.time() - started < timeout:
            time.sleep(3)
            hist = self._get(f"/history/{prompt_id}")
            if hist.get(prompt_id):
                return hist[prompt_id]
            elapsed = time.time() - started
            if on_tick and elapsed - last_note >= 15:
                last_note = elapsed
                on_tick(elapsed, self)
        raise TimeoutError(f"等待 {timeout}s 仍未完成（prompt_id={prompt_id}）")

    def download(self, item: dict, dest: Path) -> int:
        """按 history 里的 filename/subfolder/type 从 /view 取回文件。"""
        q = urllib.parse.urlencode({
            "filename": item["filename"],
            "subfolder": item.get("subfolder", ""),
            "type": item.get("type", "output"),
        })
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(f"{self.server}/view?{q}", timeout=120) as r:
            data = r.read()
        dest.write_bytes(data)
        return len(data)


# --------------------------------------------------------------------------
# API prompt 构建
# --------------------------------------------------------------------------
# 可给字面值的"控件型"输入；其余大写类型（MODEL/CLIP/VAE/LATENT…）必须靠连线
WIDGET_TYPES = {"STRING", "INT", "FLOAT", "BOOLEAN"}


def defaults_for(class_type: str, info: dict) -> dict:
    """从 /object_info 里取出该节点所有能直接给字面值的必填输入及其默认值。

    ComfyUI 的 required 字段在 API 提交时**必须出现**，但很多是模型配方的一部分
    （temperature / top_p / repetition_penalty …）。与其在脚本里抄一份会过期的清单，
    不如直接问后端要默认值 —— 少了会被拒绝提交，多了会被静默丢弃。
    """
    spec = (info.get(class_type) or {}).get("input", {}).get("required", {}) or {}
    out: dict = {}
    for name, decl in spec.items():
        if not isinstance(decl, (list, tuple)) or not decl:
            continue
        typ = decl[0]
        opts = decl[1] if len(decl) > 1 and isinstance(decl[1], dict) else {}
        # 已经是连线输入，不能给字面值
        if opts.get("forceInput"):
            continue
        # 下拉：可能是 "COMBO"+options，也可能是直接给选项数组
        if typ == "COMBO" or isinstance(typ, (list, tuple)):
            options = typ if isinstance(typ, (list, tuple)) else (opts.get("options") or [])
            if options:
                first = options[0]
                # 动态 combo 的选项是 {key, inputs} 结构，取 key 字符串
                if isinstance(first, dict) and "key" in first:
                    first = first["key"]
                out[name] = opts.get("default", first)
            continue
        # 动态 combo（SaveAudioAdvanced.format / SaveText.format）：给选项键字符串
        if typ == "COMFY_DYNAMICCOMBO_V3":
            options = opts.get("options") or []
            if options and isinstance(options[0], dict) and "key" in options[0]:
                out[name] = options[0]["key"]
            continue
        if typ in WIDGET_TYPES and "default" in opts:
            out[name] = opts["default"]
    return out


def build_prompt(brief: dict, settings: dict, info: dict) -> tuple[dict, dict]:
    """按 brief 拼出 ComfyUI API prompt。

    返回 (prompt, meta)。meta 记录实际下发了哪些参数，方便排错和复现。
    关键点：所有可选输入都先跟 /object_info 取交集，
    前端有、后端没有的字段（control_after_generate 之类）不会被下发。
    """
    def keep(class_type: str, wanted: dict) -> dict:
        """先铺后端默认值，再用明确指定的值覆盖；最后剔除后端不认识的键。

        顺序很重要：默认值保证 required 输入不缺席，显式值保证我们的意图优先。
        """
        allowed = Comfy.node_inputs(class_type, info)
        merged = defaults_for(class_type, info)
        merged.update(wanted)
        # 取不到定义时（节点不存在）原样返回，让 ComfyUI 报真正的错
        return {k: v for k, v in merged.items() if not allowed or k in allowed}

    ckpt = settings["checkpoint"]
    seed = int(brief.get("seed") or 0)
    seconds = float(brief["seconds"])
    use_abc = bool(brief.get("use_abc", True))

    prompt: dict[str, dict] = {}
    prompt["1"] = {
        "class_type": "CheckpointLoaderSimple",
        "inputs": {"ckpt_name": ckpt},
    }

    abc_meta = None
    if use_abc:
        abc_inputs = keep("YuE2GenerateABC", {
            "clip": ["1", 1],
            "style": brief["style"],
            "lyrics": brief["lyrics"],
            "seed": seed,
            "mode": brief.get("mode", "full"),
        })
        prompt["2"] = {"class_type": "YuE2GenerateABC", "inputs": abc_inputs}
        abc_meta = dict(abc_inputs)

    music_wanted = {
        "clip": ["1", 1],
        "style": brief["style"],
        "lyrics": brief["lyrics"],
        "seed": seed,
        "mode": brief.get("mode", "full"),
        "max_duration": seconds,
    }
    if use_abc:
        music_wanted["abc"] = ["2", 0]
    prompt["3"] = {
        "class_type": "YuE2GenerateMusic",
        "inputs": keep("YuE2GenerateMusic", music_wanted),
    }

    prompt["4"] = {
        "class_type": "EmptyYuE2LatentAudio",
        "inputs": {"seconds": ["3", 1], "batch_size": 1},
    }
    prompt["5"] = {
        "class_type": "ConditioningZeroOut",
        "inputs": {"conditioning": ["3", 0]},
    }
    prompt["6"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": ["1", 0],
            "positive": ["3", 0],
            "negative": ["5", 0],
            "latent_image": ["4", 0],
            "seed": seed,
            "steps": int(settings["steps"]),
            "cfg": float(settings["cfg"]),
            "sampler_name": settings["sampler"],
            "scheduler": settings["scheduler"],
            "denoise": 1.0,
        },
    }
    prompt["7"] = {
        "class_type": "VAEDecodeAudio",
        "inputs": {"samples": ["6", 0], "vae": ["1", 2]},
    }
    # 动态 combo：必须传选项键字符串
    prompt["8"] = {
        "class_type": "SaveAudioAdvanced",
        "inputs": {
            "audio": ["7", 0],
            "filename_prefix": brief.get("filename_prefix", "yue2"),
            "format": brief.get("format", "flac"),
        },
    }
    # 乐谱必须单独存：YuE2GenerateABC 的 output_node 是 False，
    # 它的 abc 输出**不会**出现在 /history 的 outputs 里，只有接上输出节点才拿得到。
    if use_abc and "SaveText" in info:
        prompt["9"] = {
            "class_type": "SaveText",
            "inputs": keep("SaveText", {
                "text": ["2", 0],
                "filename_prefix": brief.get("abc_prefix",
                                             brief.get("filename_prefix", "yue2") + "_score"),
            }),
        }

    meta = {
        "checkpoint": ckpt,
        "seed": seed,
        "seconds": seconds,
        "mode": brief.get("mode", "full"),
        "use_abc": use_abc,
        "abc_inputs": abc_meta,
        "steps": settings["steps"],
        "cfg": settings["cfg"],
    }
    return prompt, meta


def format_node_errors(payload: dict) -> str:
    """把 ComfyUI 的 node_errors 翻译成能直接照做的中文提示。"""
    lines = [f"ComfyUI 拒绝了这次提交：{payload.get('error', {}).get('message', '未知错误')}"]
    tips = {
        "required_input_missing": "该输入是 required，必须出现在 API prompt 里（脚本会从 /object_info 自动补默认值，若仍报此错说明节点版本有变）",
        "value_not_in_list": "取值不在可选列表里 —— 多半是模型文件名写错，或该权重没装在当前 ComfyUI",
        "value_bigger_than_max": "数值超过节点上限",
        "value_smaller_than_min": "数值低于节点下限",
        "invalid_input_type": "参数类型不对（典型：动态 combo 要传选项键字符串，不能传 dict）",
    }
    for node_id, err in (payload.get("node_errors") or {}).items():
        for e in err.get("errors") or []:
            kind = e.get("type", "")
            lines.append(f"  节点 {node_id} ({err.get('class_type', '?')}) "
                         f"{e.get('details', '')}: {e.get('message', '')}")
            if kind in tips:
                lines.append(f"    → {tips[kind]}")
    return "\n".join(lines)


def find_outputs(entry: dict) -> tuple[list[dict], list[dict]]:
    """从 history 条目里挖出音频与文本产物，返回 (audios, texts)。

    两个都是 `[{filename, subfolder, type}]` 形式的文件引用 —— 文本节点存的是文件，
    不是内联字符串，所以同样要走 /view 下载。
    """
    audios: list[dict] = []
    texts: list[dict] = []
    for _node_id, out in (entry.get("outputs") or {}).items():
        for a in out.get("audio") or []:
            if isinstance(a, dict) and a.get("filename"):
                audios.append(a)
        for t in out.get("text") or []:
            if isinstance(t, dict) and t.get("filename"):
                texts.append(t)
            elif isinstance(t, str):
                texts.append({"filename": "score.abc", "subfolder": "", "type": "inline",
                              "_inline": t})
    return audios, texts


def die(msg: str, code: int = 1) -> None:
    print(f"✗ {msg}", file=sys.stderr)
    raise SystemExit(code)


def ok(msg: str) -> None:
    print(f"✓ {msg}")
