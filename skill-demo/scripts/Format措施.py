#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将通用措施.json 转为 Markdown 文本。

优先把结果写到 stdout（内存/管道），仅在指定 -o/--output 时落盘。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

CAPA_KEYS = ("纠正", "根本原因", "纠正措施", "预防措施")
LIST_WRAPPER_KEYS = (
    "措施分类",
    "分类",
    "通用措施",
    "categories",
    "items",
    "data",
    "measures",
    "list",
)
TITLE_KEYS = ("类别", "分类", "名称", "name", "title", "场景", "问题类型", "类型")


def _as_text_block(value: Any) -> str:
    """把任意 JSON 值收成 Markdown 正文（列表或段落）。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        lines: list[str] = []
        for item in value:
            if isinstance(item, (dict, list)):
                nested = _as_text_block(item)
                if nested:
                    lines.append(nested)
            else:
                text = _as_text_block(item)
                if text:
                    lines.append(f"- {text}")
        return "\n".join(lines)
    if isinstance(value, dict):
        # 若是标准四字段对象，按 CAPA 小节展开
        if any(k in value for k in CAPA_KEYS):
            return _render_capa_sections(value, heading_level=0)
        parts: list[str] = []
        for key, val in value.items():
            body = _as_text_block(val)
            if not body:
                continue
            if "\n" in body:
                parts.append(f"**{key}**\n{body}")
            else:
                parts.append(f"- **{key}**：{body}")
        return "\n".join(parts)
    return str(value).strip()


def _render_capa_sections(obj: dict[str, Any], heading_level: int) -> str:
    chunks: list[str] = []
    prefix = "#" * heading_level if heading_level else ""
    for key in CAPA_KEYS:
        if key not in obj:
            continue
        body = _as_text_block(obj[key])
        if not body:
            continue
        if prefix:
            chunks.append(f"{prefix} {key}\n\n{body}")
        else:
            chunks.append(f"**{key}**\n\n{body}")
    # 保留四字段之外的补充信息
    extras = [k for k in obj.keys() if k not in CAPA_KEYS and k not in TITLE_KEYS]
    for key in extras:
        body = _as_text_block(obj[key])
        if not body:
            continue
        if prefix:
            chunks.append(f"{prefix} {key}\n\n{body}")
        else:
            chunks.append(f"**{key}**\n\n{body}")
    return "\n\n".join(chunks)


def _item_title(item: dict[str, Any], index: int) -> str:
    for key in TITLE_KEYS:
        raw = item.get(key)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return f"措施项 {index}"


def _looks_like_capa(obj: dict[str, Any]) -> bool:
    return sum(1 for k in CAPA_KEYS if k in obj) >= 2


def json_to_markdown(data: Any) -> str:
    """把通用措施 JSON 转成可供模型阅读的 Markdown。"""
    lines: list[str] = ["# 通用措施参考", "", "> 来源：用户传入的通用措施.json", ""]

    if isinstance(data, list):
        lines.extend(_render_sequence(data))
    elif isinstance(data, dict):
        rendered = False
        for wrapper in LIST_WRAPPER_KEYS:
            if wrapper in data and isinstance(data[wrapper], list):
                intro = {
                    k: v
                    for k, v in data.items()
                    if k != wrapper and not isinstance(v, (list, dict))
                }
                if intro:
                    meta = _as_text_block(intro)
                    if meta:
                        lines.append(meta)
                        lines.append("")
                lines.extend(_render_sequence(data[wrapper]))
                rendered = True
                break
        if not rendered:
            if _looks_like_capa(data) and not any(
                isinstance(v, list) and v and isinstance(v[0], dict) for v in data.values()
            ):
                title = _item_title(data, 1)
                if title != "措施项 1":
                    lines.append(f"## {title}")
                    lines.append("")
                body = _render_capa_sections(data, heading_level=3)
                lines.append(body if body else _as_text_block(data))
            else:
                # 顶层以分类名为键
                only_dict_values = all(
                    isinstance(v, (dict, list, str)) for v in data.values()
                )
                if only_dict_values and data:
                    for idx, (name, payload) in enumerate(data.items(), start=1):
                        lines.append(f"## {name}")
                        lines.append("")
                        if isinstance(payload, list):
                            lines.extend(_render_sequence(payload, heading="###"))
                        elif isinstance(payload, dict):
                            if _looks_like_capa(payload):
                                lines.append(_render_capa_sections(payload, heading_level=3))
                            else:
                                lines.append(_as_text_block(payload))
                        else:
                            text = _as_text_block(payload)
                            if text:
                                lines.append(text)
                        if idx != len(data):
                            lines.append("")
                else:
                    lines.append(_as_text_block(data))
    else:
        lines.append(_as_text_block(data))

    text = "\n".join(lines).strip() + "\n"
    # 压缩过多空行
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text


def _render_sequence(items: list[Any], heading: str = "##") -> list[str]:
    out: list[str] = []
    for idx, item in enumerate(items, start=1):
        if isinstance(item, dict):
            title = _item_title(item, idx)
            out.append(f"{heading} {title}")
            out.append("")
            if _looks_like_capa(item):
                out.append(_render_capa_sections(item, heading_level=len(heading) + 1))
            else:
                out.append(_as_text_block(item))
        else:
            out.append(f"{heading} 措施项 {idx}")
            out.append("")
            out.append(_as_text_block(item))
        out.append("")
    return out


def _load_json(raw: str) -> Any:
    raw = raw.strip()
    if not raw:
        raise ValueError("输入为空，不是有效的 JSON")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 解析失败：{exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="将通用措施.json 转为 Markdown。默认打印到 stdout，不写文件。"
    )
    parser.add_argument(
        "json_path",
        nargs="?",
        help="通用措施.json 路径；与 --stdin 互斥",
    )
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="从标准输入读取 JSON",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="可选：把 Markdown 写到该路径（默认不落盘）",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="读写编码，默认 utf-8",
    )
    args = parser.parse_args(argv)

    if args.stdin and args.json_path:
        print("不可同时指定文件路径和 --stdin", file=sys.stderr)
        return 2
    if not args.stdin and not args.json_path:
        print("请提供 JSON 文件路径，或使用 --stdin", file=sys.stderr)
        return 2

    try:
        if args.stdin:
            raw = sys.stdin.read()
        else:
            path = Path(args.json_path)
            if not path.is_file():
                print(f"找不到文件：{path}", file=sys.stderr)
                return 2
            raw = path.read_text(encoding=args.encoding)
        data = _load_json(raw)
        markdown = json_to_markdown(data)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"读取失败：{exc}", file=sys.stderr)
        return 1

    if args.output:
        out_path = Path(args.output)
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(markdown, encoding=args.encoding)
        except OSError as exc:
            print(f"写入失败：{exc}", file=sys.stderr)
            return 1
        # 落盘时仍向 stdout 打一份，方便调用方直接用内存结果
        sys.stdout.write(markdown)
        if not markdown.endswith("\n"):
            sys.stdout.write("\n")
        return 0

    sys.stdout.write(markdown)
    if not markdown.endswith("\n"):
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
