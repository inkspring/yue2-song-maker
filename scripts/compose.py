"""从 brief 生成一首歌：提交 ComfyUI → 轮询 → 下载音频 → 存 ABC 乐谱 → 写清单。

用法：
  python scripts/compose.py my-brief.json
  python scripts/compose.py my-brief.json --dry-run        # 只校验+打印 prompt，不提交
  python scripts/compose.py my-brief.json --seed 12345     # 临时换 seed 试听
  python scripts/compose.py my-brief.json --seconds 60     # 临时改时长
  python scripts/compose.py my-brief.json --no-abc         # 跳过 ABC 规划（更快）

退出码：0 成功 / 2 校验失败或执行报错 / 3 超时
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib_yue2 import (  # noqa: E402
    Comfy, build_prompt, die, find_outputs, lint_brief,
    load_brief, load_settings, ok, print_lint, use_utf8_stdio,
)

use_utf8_stdio()

SKILL_ROOT = Path(__file__).resolve().parent.parent


def resolve_out(brief: dict, brief_path: Path, root: Path) -> Path:
    """输出路径：brief 里写了就用（相对当前目录），没写就用 <brief 同名>.flac。"""
    raw = (brief.get("output") or "").strip()
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else (root / p)
    return root / f"{brief['title']}.flac"


def main() -> int:
    ap = argparse.ArgumentParser(description="YuE2 从 brief 生成一首歌")
    ap.add_argument("brief", help="歌曲输入 JSON（见 templates/song-brief.example.json）")
    ap.add_argument("--settings", default="settings.json")
    ap.add_argument("--out", default=None, help="覆盖 brief 里的 output")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--seconds", type=float, default=None)
    ap.add_argument("--no-abc", action="store_true", help="跳过 ABC 乐谱规划")
    ap.add_argument("--dry-run", action="store_true", help="只校验并打印计划，不提交")
    ap.add_argument("--force", action="store_true", help="输出已存在也覆盖")
    args = ap.parse_args()

    settings = load_settings(args.settings)
    brief = load_brief(args.brief)
    if args.seed is not None:
        brief["seed"] = args.seed
    if args.seconds is not None:
        brief["seconds"] = args.seconds
    if args.no_abc:
        brief["use_abc"] = False

    out = Path(args.out) if args.out else resolve_out(brief, Path(args.brief), Path.cwd())
    if out.exists() and not args.force:
        die(f"{out} 已存在。换个 output，或加 --force 覆盖。")

    print(f"曲名    : {brief['title']}")
    print(f"时长上限: {brief['seconds']} s · mode={brief.get('mode')} · seed={brief['seed']}")
    print(f"ABC 规划: {'开' if brief.get('use_abc', True) else '关'}")
    print(f"输出    : {out}")
    print(f"\n[1/4] 提示词体检")

    if not print_lint(lint_brief(brief)):
        die("有 P0 问题，改完再来（YuE2 不会替你猜结构）。", 2)

    cli = Comfy(settings["server"])
    if not cli.alive():
        die(f"连不上 ComfyUI：{settings['server']}\n"
            "  先跑 python scripts/doctor.py 看具体缺什么。", 2)

    info = cli.object_info()
    prompt, meta = build_prompt(brief, settings, info)

    print(f"\n[2/4] 组装 API prompt（{len(prompt)} 个节点）")
    if meta["abc_inputs"] is None:
        print("  跳过 YuE2GenerateABC（直接由 style+lyrics 出歌）")
    for key in ("checkpoint", "seed", "seconds", "mode"):
        print(f"  {key:12}= {meta[key]}")

    if args.dry_run:
        print("\n--dry-run：完整 API prompt 如下（未提交）")
        print(json.dumps(prompt, ensure_ascii=False, indent=2)[:4000])
        return 0

    print(f"\n[3/4] 提交并等待（超时 {settings['timeout']} s）")

    def tick(elapsed: float, c: Comfy) -> None:
        try:
            with __import__("urllib.request", fromlist=["urlopen"]).urlopen(
                    f"{c.server}/queue", timeout=10) as r:
                q = json.load(r)
            running = len(q.get("queue_running") or [])
            pending = len(q.get("queue_pending") or [])
            print(f"  … {elapsed:5.0f}s  运行中={running} 排队={pending}", flush=True)
        except Exception:  # noqa: BLE001
            print(f"  … {elapsed:5.0f}s", flush=True)

    try:
        pid, resp = cli.submit(prompt, client_id=f"yue2-skill-{uuid.uuid4().hex[:8]}")
    except RuntimeError as exc:
        die(str(exc), 2)
    if resp.get("node_errors"):
        print("节点校验错误：" + json.dumps(resp["node_errors"], ensure_ascii=False)[:1500])
        die("ComfyUI 拒绝了这次提交", 2)
    print(f"  prompt_id = {pid}")

    try:
        entry = cli.wait(pid, settings["timeout"], on_tick=tick)
    except TimeoutError as exc:
        die(f"{exc}\n  任务可能仍在跑，去 ComfyUI 界面看队列。", 3)

    status = entry.get("status") or {}
    if status.get("status_str") == "error":
        print("执行报错：" + json.dumps(status, ensure_ascii=False)[:1500])
        die("生成失败", 2)

    print(f"\n[4/4] 取回产物")
    audios, texts = find_outputs(entry)
    if not audios:
        die("跑完了但没有音频输出。确认管线末端连的是 SaveAudio/PreviewAudio 节点。", 2)

    out.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    for item in audios:
        n = cli.download(item, out)
        total += n
        ok(f"音频 {out}  ({n / 1048576:.2f} MB)")

    abc_path = out.with_suffix(".abc")
    if texts:
        item = texts[0]
        if item.get("_inline"):
            abc_path.write_text(item["_inline"], encoding="utf-8")
        else:
            cli.download(item, abc_path)
        ok(f"乐谱 {abc_path}")
    elif brief.get("use_abc", True):
        print("  ! 没拿到 ABC 乐谱：当前 ComfyUI 缺 SaveText 节点，"
              "乐谱只在界面里可见。")

    # 复现清单：下次同 seed 同参数能再出一次
    manifest = {
        "title": brief["title"],
        "brief": str(Path(args.brief).resolve()),
        "output": str(out.resolve()),
        "abc": str(abc_path.resolve()) if texts else None,
        "prompt_id": pid,
        **meta,
        "style": brief["style"],
        "lyrics": brief["lyrics"],
        "server": settings["server"],
        "created_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
    }
    mpath = out.with_suffix(".json")
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    ok(f"清单 {mpath}")

    print(f"\n下一步：python scripts/verify_song.py \"{out}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
