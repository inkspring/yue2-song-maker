"""把技能目录打成可上传到 WorkBuddy 开放平台的 zip。

规范要点（详见 @references/06-packaging.md）：
- **技能上传包 = 技能目录包**：zip 里顶层必须直接是 `<技能名>/SKILL.md`，
  不能套 `skills/<名字>/` 这种插件形态，否则平台报「压缩包缺少 SKILL.md 文件」。
- 技能**不需要** plugin.json，不要合成一个。
- frontmatter 必填 5 项：description / description_zh / description_en / version / author。
- 排除 `__pycache__`、`.git`、图标、临时产物 —— 包只装技能本身。

用法：
  python scripts/pack.py                    # 体检 + 打包到 dist/
  python scripts/pack.py --out some/dir     # 指定输出目录
  python scripts/pack.py --check            # 只体检，不打包
  python scripts/pack.py --dry-run          # 列出会打进包的文件

退出码：0 成功 / 2 体检有阻断 / 4 打包失败
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib_yue2 import use_utf8_stdio  # noqa: E402

use_utf8_stdio()

SKILL_ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = SKILL_ROOT.name

REQUIRED_FIELDS = ["description", "description_zh", "description_en", "version", "author"]

# 不进包的东西（仓库元数据、运行时产物、图标——图标是上架表单单独交的）
EXCLUDE_DIRS = {"__pycache__", ".git", ".idea", ".vscode", "node_modules",
                "dist", "icons", ".tmp", "out"}
EXCLUDE_FILES = {".DS_Store", "Thumbs.db", ".gitignore", ".gitattributes",
                 "README.md", "LICENSE", "LICENSE.txt"}
EXCLUDE_PATTERNS = ["*.pyc", "*.pyo", "*.log", "*.zip"]


def parse_frontmatter(text: str) -> dict:
    """极简 YAML frontmatter 解析：只处理本技能用到的 key: value 形式。

    不引第三方 yaml，保证零依赖也能跑。
    """
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        return {}
    data: dict = {}
    key = None
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        # 列表项（keywords: 下的 - xxx）
        if line.lstrip().startswith("- "):
            if key:
                data.setdefault(key, [])
                if isinstance(data[key], list):
                    data[key].append(line.lstrip()[2:].strip())
            continue
        if ":" in line:
            k, _, v = line.partition(":")
            key = k.strip()
            v = v.strip()
            data[key] = v if v else []
    return data


def audit() -> list[tuple[str, str]]:
    """体检技能目录，返回 [(级别, 说明)]。P0=阻断上传。"""
    issues: list[tuple[str, str]] = []

    skill_md = SKILL_ROOT / "SKILL.md"
    if not skill_md.exists():
        issues.append(("P0", "SKILL.md 不在技能目录第一层 —— 平台会报「缺少 SKILL.md」"))
        return issues

    text = skill_md.read_text(encoding="utf-8")
    fm = parse_frontmatter(text)
    if not fm:
        issues.append(("P0", "SKILL.md 缺 YAML frontmatter（--- 包起来的那段）"))
        return issues

    for field in REQUIRED_FIELDS:
        val = fm.get(field)
        if not val or (isinstance(val, str) and not val.strip()):
            issues.append(("P0", f"frontmatter 缺必填字段 `{field}`"))

    if isinstance(fm.get("name"), str) and fm["name"] != SKILL_NAME:
        issues.append(("P1", f"frontmatter name={fm['name']} 与目录名 {SKILL_NAME} 不一致，"
                              "建议改成一致，避免加载后标识混乱"))

    ver = fm.get("version")
    if isinstance(ver, str) and not re.match(r"^\d+\.\d+\.\d+", ver):
        issues.append(("P1", f"version={ver} 不是 semver 格式（建议 1.0.0）"))

    # 引用的 references 是否真实存在
    for ref in set(re.findall(r"@(references/[\w\-./\u4e00-\u9fff]+\.md)", text)):
        if not (SKILL_ROOT / ref).exists():
            issues.append(("P0", f"SKILL.md 引用了不存在的文件：{ref}"))

    # 脚本是否能编译
    for py in (SKILL_ROOT / "scripts").glob("*.py"):
        try:
            compile(py.read_text(encoding="utf-8"), str(py), "exec")
        except SyntaxError as exc:
            issues.append(("P0", f"{py.name} 语法错误：{exc}"))

    # 硬编码个人路径（上架前应脱敏）
    personal = re.findall(r"[A-Za-z]:\\\\?(?:Users|workspace)\\\\?[\w\\\-]+", text)
    if personal:
        issues.append(("P1", f"SKILL.md 里有硬编码的绝对路径 {personal[:2]}，"
                              "分发出去别人用不了，建议改成相对路径"))

    if not (SKILL_ROOT / "settings.json").exists():
        issues.append(("P1", "缺 settings.json，脚本会用内置默认值"))

    return issues


def collect_files() -> list[Path]:
    """取所有该打进包的文件（相对技能根）。"""
    files: list[Path] = []
    for p in sorted(SKILL_ROOT.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(SKILL_ROOT)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if rel.name in EXCLUDE_FILES:
            continue
        if any(fnmatch.fnmatch(rel.name, pat) for pat in EXCLUDE_PATTERNS):
            continue
        files.append(p)
    return files


def build_zip(files: list[Path], dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.unlink()
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in files:
            # ★ 关键：arcname 带上技能目录名，形成 `<技能名>/SKILL.md`
            arc = Path(SKILL_NAME) / f.relative_to(SKILL_ROOT)
            zf.write(f, arc.as_posix())


def verify_zip(dest: Path) -> list[str]:
    """回读 zip，确认结构与平台要求一致。"""
    problems: list[str] = []
    with zipfile.ZipFile(dest) as zf:
        names = zf.namelist()
    if not names:
        return ["zip 是空的"]

    tops = {n.split("/")[0] for n in names}
    if tops != {SKILL_NAME}:
        problems.append(f"顶层目录应只有 `{SKILL_NAME}/`，实际是 {sorted(tops)}")

    if f"{SKILL_NAME}/SKILL.md" not in names:
        problems.append(f"缺 `{SKILL_NAME}/SKILL.md`（平台会报「压缩包缺少 SKILL.md 文件」）")

    # 确认没有把仓库元数据打进去
    bad = [n for n in names
           if "__pycache__" in n or "/.git/" in n or n.endswith(".pyc")]
    if bad:
        problems.append(f"包内混入了应排除的文件：{bad[:3]}")

    # 确认没有插件形态的清单
    if any(".codebuddy-plugin" in n or ".workbuddy-plugin" in n for n in names):
        problems.append("技能包里不该有 plugin.json（那是专家/插件那条线）")

    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description="打包 YuE2 写歌技能为可上传 zip")
    ap.add_argument("--out", default="dist", help="输出目录（默认 dist/）")
    ap.add_argument("--check", action="store_true", help="只体检")
    ap.add_argument("--dry-run", action="store_true", help="列出会打包的文件")
    ap.add_argument("--json", action="store_true", help="体检结果用 JSON 输出")
    args = ap.parse_args()

    print(f"技能目录：{SKILL_ROOT}\n")

    issues = audit()
    if args.json:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    else:
        print("体检：")
        if not issues:
            print("  ✓ 全部通过")
        for level, msg in issues:
            print(f"  {'✗' if level == 'P0' else '!'} [{level}] {msg}")

    if any(lv == "P0" for lv, _ in issues):
        print("\n有 P0，修完再打包。")
        return 2
    if args.check:
        return 0

    files = collect_files()
    if args.dry_run:
        print(f"\n会打进包的文件（{len(files)} 个）：")
        for f in files:
            print(f"  {SKILL_NAME}/{f.relative_to(SKILL_ROOT).as_posix()}")
        return 0

    dest = Path(args.out) / f"{SKILL_NAME}.zip"
    if not dest.is_absolute():
        dest = SKILL_ROOT / dest
    try:
        build_zip(files, dest)
    except OSError as exc:
        print(f"打包失败：{exc}")
        return 4

    problems = verify_zip(dest)
    size_kb = dest.stat().st_size / 1024
    print(f"\n已打包：{dest}  ({size_kb:.1f} KB, {len(files)} 个文件)")
    if problems:
        print("\n包结构校验失败：")
        for p in problems:
            print(f"  ✗ {p}")
        return 4
    print("包结构校验：✓ 顶层 <技能名>/SKILL.md 正确")
    return 0


if __name__ == "__main__":
    sys.exit(main())
