"""环境自检：把「从零到出歌」的每一个前置条件都探一遍，缺什么直接说怎么补。

用法：
  python scripts/doctor.py                 # 体检，只读
  python scripts/doctor.py --json          # 机器读
  python scripts/doctor.py --require-all   # 有 P0 问题就返回非 0（CI / 首次上手用）

退出码：0 可用 / 1 有 P1（能跑但不完整）/ 2 有 P0（跑不起来）
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib_yue2 import Comfy, load_settings, use_utf8_stdio  # noqa: E402

use_utf8_stdio()

# 出歌必需 / 可选节点
REQUIRED_NODES = [
    "CheckpointLoaderSimple",
    "YuE2GenerateMusic",
    "EmptyYuE2LatentAudio",
    "ConditioningZeroOut",
    "KSampler",
    "VAEDecodeAudio",
    "SaveAudioAdvanced",
]
OPTIONAL_NODES = ["YuE2GenerateABC", "YuE2GenerateMusicCover"]

# 出歌必需的模型文件（放 ComfyUI/models/ 下对应子目录）
REQUIRED_MODELS = [
    ("checkpoints", "yue2_3b_int8_convrot.safetensors", "主 checkpoint（INT8，快、显存占用低）"),
    ("checkpoints", "yue2_3b_bf16.safetensors", "主 checkpoint（BF16，定稿用，可选）"),
]
REQUIRED_PACKAGES = [("soundfile", "读音频做验收"), ("numpy", "算响度/峰值做验收")]


class Report:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, level: str, item: str, detail: str, fix: str = "") -> None:
        self.items.append({"level": level, "item": item, "detail": detail, "fix": fix})

    def worst(self) -> int:
        if any(i["level"] == "P0" for i in self.items):
            return 2
        if any(i["level"] == "P1" for i in self.items):
            return 1
        return 0

    def render(self) -> None:
        icons = {"OK": "✓", "P1": "!", "P0": "✗"}
        for it in self.items:
            print(f"  {icons.get(it['level'], '?')} {it['item']}: {it['detail']}")
            if it["fix"]:
                for line in it["fix"].splitlines():
                    print(f"      → {line}")
        counts = {lv: sum(1 for i in self.items if i["level"] == lv)
                  for lv in ("P0", "P1", "OK")}
        print(f"\n  汇总：通过 {counts['OK']} · 建议 {counts['P1']} · 阻断 {counts['P0']}")
        if counts["P0"]:
            print("  有阻断项，先按上面的 → 修好再出歌。")
        elif counts["P1"]:
            print("  可以出歌；带上建议项会更稳。")
        else:
            print("  全部通过，可以直接出歌。")


def check_python(rep: Report) -> None:
    v = sys.version_info
    if v < (3, 8):
        rep.add("P0", "Python", f"{v.major}.{v.minor}", "需要 3.8+，建议 3.10~3.12。")
    else:
        rep.add("OK", "Python", f"{v.major}.{v.minor}.{v.micro}")

    missing = []
    for mod, why in REQUIRED_PACKAGES:
        try:
            __import__(mod)
        except ImportError:
            missing.append((mod, why))
    if missing:
        names = ", ".join(m for m, _ in missing)
        rep.add("P0", "Python 依赖", f"缺 {names}（验收环节需要）",
                f"python -m pip install {' '.join(m for m, _ in missing)}")
    else:
        rep.add("OK", "Python 依赖", ", ".join(m for m, _ in REQUIRED_PACKAGES))


def check_server(rep: Report, settings: dict) -> None:
    server = settings["server"]
    cli = Comfy(server)
    if not cli.alive():
        rep.add("P0", "ComfyUI", f"{server} 连不上",
                "1) 启动 ComfyUI（需 v0.35.0+，内置 YuE2 节点）\n"
                "2) 或改 settings.json 里的 server 指向实际地址\n"
                "3) 沙箱内需确认端口可访问，见 @references/03-troubleshooting.md")
        return
    try:
        stats = cli.stats()
        dev = (stats.get("devices") or [{}])[0]
        free = dev.get("vram_free", 0) / 1048576
        total = dev.get("vram_total", 0) / 1048576
        name = dev.get("name", "?")
        if total and free < 5500:
            rep.add("P1", "显存", f"{name} 空闲 {free:.0f}/{total:.0f} MiB，偏紧",
                    "关掉占卡的程序（其它 ComfyUI 任务 / 游戏 / 浏览器硬件加速）。\n"
                    "INT8 需要约 7 GB，BF16 需要约 10 GB。")
        else:
            rep.add("OK", "显存", f"{name} 空闲 {free:.0f}/{total:.0f} MiB")
    except Exception as exc:  # noqa: BLE001
        rep.add("P1", "显存", f"读不到 /system_stats：{exc}", "")

    # 队列
    try:
        with urllib.request.urlopen(f"{server}/queue", timeout=10) as r:
            q = json.load(r)
        running = len(q.get("queue_running") or [])
        pending = len(q.get("queue_pending") or [])
        if running or pending:
            rep.add("P1", "队列", f"运行中 {running} · 排队 {pending}",
                    "等当前任务跑完再提交，否则会和别的任务抢显存。")
        else:
            rep.add("OK", "队列", "空闲")
    except Exception as exc:  # noqa: BLE001
        rep.add("P1", "队列", f"查询失败：{exc}", "")


def check_nodes(rep: Report, settings: dict) -> None:
    cli = Comfy(settings["server"])
    try:
        info = cli.object_info()
    except Exception as exc:  # noqa: BLE001
        rep.add("P0", "节点清单", f"拉 /object_info 失败：{exc}", "确认 ComfyUI 完全启动后再试。")
        return
    missing = [n for n in REQUIRED_NODES if n not in info]
    if missing:
        rep.add("P0", "YuE2 节点", f"缺 {', '.join(missing)}",
                "ComfyUI 版本低于 0.35.0，或 YuE2 支持没编进去。\n"
                "升级 ComfyUI 到 0.35.0+（recommended 0.37+）后重启。")
    else:
        rep.add("OK", "YuE2 节点", f"{len(REQUIRED_NODES)} 个必需节点都在")

    absent = [n for n in OPTIONAL_NODES if n not in info]
    if absent:
        rep.add("P1", "可选节点", f"缺 {', '.join(absent)}",
                "不影响出歌；缺 YuE2GenerateABC 时把 brief 的 use_abc 设成 false。")

    # 关键输入名现场核对，避免版本漂移导致参数被静默丢弃
    if "YuE2GenerateMusic" in info:
        names = cli.node_inputs("YuE2GenerateMusic", info)
        need = {"style", "lyrics", "max_duration", "seed"}
        if need - names:
            rep.add("P0", "节点签名", f"YuE2GenerateMusic 缺输入 {sorted(need - names)}",
                    "节点定义与脚本预期不一致，请把 /object_info 里该节点的 input 贴出来反馈。")
        else:
            rep.add("OK", "节点签名", "YuE2GenerateMusic 输入名匹配")


def check_models(rep: Report, settings: dict) -> None:
    cli = Comfy(settings["server"])
    try:
        info = cli.object_info()
    except Exception:  # noqa: BLE001
        return
    ckpts = ((info.get("CheckpointLoaderSimple") or {})
             .get("input", {}).get("required", {}).get("ckpt_name", [None, {}])[0])
    if isinstance(ckpts, list):
        yue2 = [c for c in ckpts if "yue2" in c.lower()]
        if not yue2:
            rep.add("P0", "模型", "ComfyUI 没识别到任何 yue2 checkpoint",
                    "下载到 ComfyUI/models/checkpoints/：\n"
                    "yue2_3b_int8_convrot.safetensors（3.69 GB，日常）\n"
                    "来源：https://www.modelscope.cn/models/Comfy-Org/Yue2\n"
                    "下载前先清空 HTTP_PROXY/HTTPS_PROXY，直连更快。")
        else:
            rep.add("OK", "模型", f"可用 {', '.join(yue2)}")
            if settings["checkpoint"] not in ckpts:
                rep.add("P0", "默认权重", f"settings.checkpoint={settings['checkpoint']} 不在列表里",
                        f"改成其中一个：{', '.join(yue2)}")
    else:
        rep.add("P1", "模型", "读不到 checkpoint 列表", "")


def check_output_dir(rep: Report, settings: dict) -> None:
    out = (settings.get("comfy_output_dir") or "").strip()
    if out:
        p = Path(out)
        if p.is_dir():
            rep.add("OK", "输出目录", str(p))
        else:
            rep.add("P1", "输出目录", f"{p} 不存在", "改 settings.json，留空则只走 /view 接口下载。")
    else:
        rep.add("OK", "输出目录", "未配置，走 /view 接口下载（推荐）")


def check_ffmpeg(rep: Report) -> None:
    for exe in ("ffmpeg", "ffprobe"):
        if shutil.which(exe):
            rep.add("OK", "ffmpeg", f"{exe} 可用")
        else:
            rep.add("P1", "ffmpeg", f"找不到 {exe}",
                    "只影响做 MV / 转码 / 用 ffprobe 交叉验证，出歌不需要。")


def main() -> int:
    ap = argparse.ArgumentParser(description="YuE2 出歌环境自检")
    ap.add_argument("--settings", default="settings.json")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--require-all", action="store_true", help="有 P0 就返回非 0")
    args = ap.parse_args()

    settings = load_settings(args.settings)
    rep = Report()

    print(f"YuE2 出歌环境自检 · server={settings['server']}\n")
    check_python(rep)
    check_server(rep, settings)
    check_nodes(rep, settings)
    check_models(rep, settings)
    check_output_dir(rep, settings)
    check_ffmpeg(rep)

    if args.json:
        print(json.dumps(rep.items, ensure_ascii=False, indent=2))
    else:
        rep.render()

    code = rep.worst()
    if args.require_all and code:
        return code
    # 默认模式：只有 P0 才返回非 0，方便脚本串联
    return 2 if code == 2 else 0


if __name__ == "__main__":
    sys.exit(main())
