"""客观验收：一首歌"能听"还是"废了"，用可测量的指标说话。

我不知道生成的歌好不好听（机器无法听），但下面这些指标能挡掉绝大多数废品：
削波、静音、单声道塌陷、时长不符、结构一条直线、带宽不足。

用法：
  python scripts/verify_song.py out/song.flac
  python scripts/verify_song.py out/song.flac --json
  python scripts/verify_song.py out/song.flac --expect 120 --strict

退出码：0 通过 / 1 有警告 / 2 有硬伤
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib_yue2 import use_utf8_stdio  # noqa: E402

use_utf8_stdio()

try:
    import numpy as np
    import soundfile as sf
except ImportError:
    print("需要 numpy 和 soundfile：python -m pip install numpy soundfile")
    raise SystemExit(2)


def analyze(path: Path, expect: float | None) -> dict:
    info = sf.info(str(path))
    data, sr = sf.read(str(path), always_2d=True)

    dur = info.duration
    peak = float(np.abs(data).max()) if data.size else 0.0
    rms = float(np.sqrt((data ** 2).mean())) if data.size else 0.0
    rms_db = 20 * np.log10(rms + 1e-12)

    # 削波：达到满刻度的采样点占比
    clipped = float((np.abs(data) >= 0.999).mean())

    # 静音占比
    silent = float((np.abs(data).max(axis=1) < 1e-4).mean())

    # 立体声相关性：1.0 = 左右完全相同（假立体声）
    corr = None
    if data.shape[1] == 2 and data.shape[0] > sr:
        c = np.corrcoef(data[:, 0], data[:, 1])[0, 1]
        corr = float(c) if np.isfinite(c) else None

    # 每 15 秒 RMS，用来看段落是否有起伏
    block = max(1, 15 * sr)
    seg_db = []
    for i in range(0, len(data), block):
        seg = data[i:i + block]
        if len(seg) == 0:
            continue
        r = float(np.sqrt((seg ** 2).mean()))
        seg_db.append(round(20 * np.log10(r + 1e-12), 1))

    # 动态范围：分段 RMS 的极差。太小 = 一条直线，没有副歌起伏
    seg_range = (max(seg_db) - min(seg_db)) if len(seg_db) > 1 else 0.0

    # 频谱滚降（-60 dB 截止频率）：判断有没有"高频被砍"的故障。
    # 注意不能用"99% 能量频率"——音乐能量本就集中在低频，那个数在正常文件上也只有 2~7 kHz，
    # 没有区分度（实测 8 个样本：正常文件 11~18 kHz，见 references/02-acceptance-metrics.md）。
    rolloff_khz = None
    try:
        mono = data.mean(axis=1)
        n = min(len(mono), 1 << 19)
        if n > 4096:
            spec = np.abs(np.fft.rfft(mono[:n] * np.hanning(n)))
            freqs = np.fft.rfftfreq(n, 1 / sr)
            db = 20 * np.log10(spec + 1e-20)
            above = np.where(db > db.max() - 60)[0]
            if len(above):
                rolloff_khz = round(float(freqs[above[-1]]) / 1000, 1)
    except Exception:  # noqa: BLE001
        pass

    return {
        "file": str(path),
        "size_mb": round(path.stat().st_size / 1048576, 2),
        "samplerate": info.samplerate,
        "channels": info.channels,
        "duration": round(dur, 2),
        "format": f"{info.format}/{info.subtype}",
        "peak_db": round(20 * np.log10(peak + 1e-12), 2),
        "rms_db": round(rms_db, 1),
        "clipped_ratio": round(clipped, 6),
        "silent_ratio": round(silent, 4),
        "stereo_corr": round(corr, 3) if corr is not None else None,
        "seg_db": seg_db,
        "seg_range_db": round(seg_range, 1),
        "rolloff_khz": rolloff_khz,
        "expected": expect,
    }


def judge(m: dict) -> list[tuple[str, str]]:
    """按可测指标给出 P0/P1 判定。"""
    out: list[tuple[str, str]] = []

    if m["samplerate"] < 44100:
        out.append(("P0", f"采样率 {m['samplerate']} Hz 偏低，YuE2 正常是 48000"))
    if m["channels"] < 2:
        out.append(("P1", f"只有 {m['channels']} 声道，不是立体声"))
    if m["duration"] < 10:
        out.append(("P0", f"时长只有 {m['duration']}s，几乎可以肯定生成失败"))
    if m["silent_ratio"] > 0.5:
        out.append(("P0", f"静音占比 {m['silent_ratio'] * 100:.0f}%，大片空白"))
    elif m["silent_ratio"] > 0.2:
        out.append(("P1", f"静音占比 {m['silent_ratio'] * 100:.0f}%，偏多"))
    if m["clipped_ratio"] > 0.001:
        out.append(("P0", f"削波采样占 {m['clipped_ratio'] * 100:.2f}%，会明显破音"))
    if m["rms_db"] < -40:
        out.append(("P0", f"整体 RMS {m['rms_db']} dBFS，接近无声"))
    elif m["rms_db"] > -6:
        out.append(("P1", f"整体 RMS {m['rms_db']} dBFS，可能压得太满"))
    if m["stereo_corr"] is not None and m["stereo_corr"] > 0.99:
        out.append(("P1", f"左右声道相关 {m['stereo_corr']}，基本是假立体声"))
    if m["seg_range_db"] < 2 and m["duration"] > 40:
        out.append(("P1", f"分段 RMS 极差只有 {m['seg_range_db']} dB，"
                           "全曲没有起伏（可能没有副歌）"))
    if m["rolloff_khz"] is not None and m["rolloff_khz"] < 8:
        out.append(("P1", f"-60 dB 滚降只有 {m['rolloff_khz']} kHz，"
                           "高频异常缺失（正常样本实测 11~18 kHz）"))
    if m["expected"]:
        exp = float(m["expected"])
        if m["duration"] > exp + 1:
            out.append(("P0", f"时长 {m['duration']}s 超过上限 {exp}s"))
        elif m["duration"] < exp * 0.5:
            out.append(("P1", f"时长 {m['duration']}s 明显短于 {exp}s 上限。"
                               "模型可能提前收了尾，或提示词太长挤占了预算"))
    return out


def render(m: dict, findings: list[tuple[str, str]]) -> None:
    print(f"文件      : {m['file']}")
    print(f"大小      : {m['size_mb']} MB")
    print(f"格式      : {m['format']} · {m['samplerate']} Hz · {m['channels']} ch")
    print(f"时长      : {m['duration']} s ({m['duration'] / 60:.2f} 分)")
    print(f"峰值      : {m['peak_db']} dBFS")
    print(f"整体 RMS  : {m['rms_db']} dBFS")
    print(f"削波占比  : {m['clipped_ratio'] * 100:.3f}%")
    print(f"静音占比  : {m['silent_ratio'] * 100:.2f}%")
    if m["stereo_corr"] is not None:
        print(f"左右相关  : {m['stereo_corr']} （1.0 = 完全单声道）")
    if m["rolloff_khz"] is not None:
        print(f"高频滚降  : {m['rolloff_khz']} kHz (-60 dB 截止)")
    print(f"分段起伏  : 极差 {m['seg_range_db']} dB")

    print("\n每 15 秒 RMS（看结构有没有起伏）：")
    for i, db in enumerate(m["seg_db"]):
        bar = "#" * max(0, int((db + 60) / 2))
        print(f"  {i * 15:>4}-{min(m['duration'], (i + 1) * 15):>4.0f}s {db:6.1f}  {bar}")

    print("\n判定：")
    if not findings:
        print("  ✓ 全部指标正常")
        return
    for level, msg in findings:
        print(f"  {'✗' if level == 'P0' else '!'} [{level}] {msg}")


def main() -> int:
    ap = argparse.ArgumentParser(description="YuE2 出歌客观验收")
    ap.add_argument("audio")
    ap.add_argument("--expect", type=float, default=None, help="期望时长上限（秒）")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="有 P1 也返回非 0")
    args = ap.parse_args()

    p = Path(args.audio)
    if not p.exists():
        print(f"找不到文件：{p}")
        return 2

    m = analyze(p, args.expect)
    findings = judge(m)
    if args.json:
        print(json.dumps({**m, "findings": findings}, ensure_ascii=False, indent=2))
    else:
        render(m, findings)

    if any(lv == "P0" for lv, _ in findings):
        return 2
    if findings and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
