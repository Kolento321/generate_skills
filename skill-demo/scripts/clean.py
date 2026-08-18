#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兜底清理整改措施技能产生的临时文件。

技能结束时必须调用。删除遗留的 通用措施_new.md / 措施_new.md 等，不触碰
references/通用措施.md 以及用户原始 JSON。
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

TEMP_FILENAMES = (
    "通用措施_new.md",
    "措施_new.md",
    "整改措施_tmp.json",
    "整改措施_new.json",
    "capa_tmp.json",
    "format_measures_tmp.md",
)

TEMP_SUFFIXES = (
    ".skill-demo.tmp.md",
    ".skill-demo.tmp.json",
)


def _skill_root_from_script() -> Path:
    return Path(__file__).resolve().parent.parent


def candidate_dirs(skill_root: Path, extra_cwd: Path | None) -> list[Path]:
    dirs: list[Path] = []
    seen: set[Path] = set()

    def add(path: Path) -> None:
        resolved = path.resolve()
        if resolved in seen or not resolved.is_dir():
            return
        seen.add(resolved)
        dirs.append(resolved)

    add(skill_root)
    add(skill_root / "references")
    add(skill_root / "scripts")
    add(Path.cwd())
    if extra_cwd is not None:
        add(extra_cwd)
    add(Path(tempfile.gettempdir()))
    return dirs


def find_temp_files(roots: list[Path]) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        for name in TEMP_FILENAMES:
            path = (root / name).resolve()
            if path in seen:
                continue
            seen.add(path)
            if path.is_file():
                found.append(path)
        try:
            for path in root.iterdir():
                resolved = path.resolve()
                if resolved in seen or not path.is_file():
                    continue
                if any(path.name.endswith(suf) for suf in TEMP_SUFFIXES):
                    seen.add(resolved)
                    found.append(resolved)
        except OSError:
            continue
    return found


def is_protected(path: Path, skill_root: Path) -> bool:
    """禁止删除内置参考和脚本自身。"""
    protected = {
        (skill_root / "references" / "通用措施.md").resolve(),
        (skill_root / "SKILL.md").resolve(),
    }
    if path in protected:
        return True
    if path.parent.resolve() == (skill_root / "scripts").resolve() and path.suffix == ".py":
        return True
    return False


def clean(skill_root: Path, extra_cwd: Path | None, dry_run: bool) -> list[Path]:
    roots = candidate_dirs(skill_root, extra_cwd)
    removed: list[Path] = []
    for path in find_temp_files(roots):
        if is_protected(path, skill_root):
            continue
        if dry_run:
            removed.append(path)
            continue
        try:
            path.unlink()
            removed.append(path)
        except OSError as exc:
            print(f"未能删除 {path}: {exc}", file=sys.stderr)
    return removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="清理整改措施技能遗留临时文件")
    parser.add_argument(
        "--skill-root",
        default=str(_skill_root_from_script()),
        help="技能根目录（含 SKILL.md），默认取本脚本的上一级",
    )
    parser.add_argument(
        "--cwd",
        default=None,
        help="额外扫描的工作目录",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只列出将删除的文件，不真正删除",
    )
    args = parser.parse_args(argv)

    skill_root = Path(args.skill_root).expanduser()
    extra = Path(args.cwd).expanduser() if args.cwd else None
    removed = clean(skill_root, extra, args.dry_run)

    if not removed:
        print("clean: 无遗留临时文件")
        return 0

    verb = "将删除" if args.dry_run else "已删除"
    for path in removed:
        print(f"clean: {verb} {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
