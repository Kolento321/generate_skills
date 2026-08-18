#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""整改措施结构化 JSON 校验：硬校验 + 软业务校验。

退出码 0 = pass，非 0 = fail。stdout 打印 PASS/FAIL 及原因，供生成步骤打回使用。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

REQUIRED_KEYS = ("纠正", "根本原因", "纠正措施", "预防措施")

PLACEHOLDER_PATTERNS = [
    re.compile(r"\bXXX\b", re.I),
    re.compile(r"\bTODO\b", re.I),
    re.compile(r"\bTBD\b", re.I),
    re.compile(r"待补充"),
    re.compile(r"待填写"),
    re.compile(r"待完善"),
    re.compile(r"待定"),
    re.compile(r"占位"),
    re.compile(r"lorem ipsum", re.I),
    re.compile(r"请填写"),
    re.compile(r"此处(填写|省略|替换)"),
    re.compile(r"xxx", re.I),
    re.compile(r"。。。{1,}"),
    re.compile(r"\.{3,}"),
]

# 纠正：立即处置现场/实物
CORRECTION_HINTS = (
    "隔离",
    "标识",
    "停机",
    "停用",
    "更换",
    "换件",
    "返工",
    "返修",
    "应急",
    "立即",
    "当场",
    "封存",
    "召回",
    "挑选",
    "分选",
    "报废",
    "让步",
    "堵漏",
    "断电",
    "关阀",
    "清场",
    "疏散",
    "通知",
    "围蔽",
    "警戒",
    "替换",
    "复位",
    "紧固",
    "补焊",
    "擦拭",
    "清理",
    "排出",
    "卸载",
    "下线",
    "截留",
    "冻结",
    "暂停",
)

# 纠正措施：改系统、改标准、改防错
CORRECTIVE_HINTS = (
    "修订",
    "完善",
    "更新",
    "增加",
    "加装",
    "改造",
    "标准化",
    "防错",
    "作业指导",
    "SOP",
    "工艺",
    "点检",
    "培训并考核",
    "培训考核",
    "纳入",
    "制度",
    "规程",
    "参数",
    "阈值",
    "联锁",
    "报警",
    "工装",
    "夹具",
    "图纸",
    "BOM",
    "FMEA",
    "控制计划",
    "维护保养",
    "校验",
    "校准",
    "评审",
    "验证有效",
    "有效性验证",
    "目视化",
    "清单",
)

# 预防措施：横向 / 体系
PREVENTIVE_HINTS = (
    "横向",
    "同类",
    "其他工序",
    "其他产线",
    "其他班组",
    "其他工厂",
    "其他产品",
    "类似",
    "举一反三",
    "体系",
    "纳入",
    "标准化",
    "控制计划",
    "FMEA",
    "审核",
    "监察",
    "共享",
    "通报",
    "经验教训",
    "案例",
    "全厂",
    "全工序",
    "供应商",
    "客户处",
)

SHALLOW_ROOT_EXACT = {
    "操作失误",
    "人为失误",
    "人员失误",
    "员工不认真",
    "态度不好",
    "质量意识不强",
    "疏忽",
    "大意",
    "未按规定操作",
    "不小心",
    "原因不明",
}

ROOT_CAUSE_HINTS = (
    "原因",
    "导致",
    "未",
    "缺乏",
    "缺失",
    "不足",
    "失效",
    "缺陷",
    "未落实",
    "未执行",
    "未覆盖",
    "未识别",
    "设计",
    "管理",
    "标准",
    "点检",
    "培训",
    "防护",
    "防错",
    "检测",
    "流出",
    "为何",
    "因为",
    "由于",
    "造成",
    "引起",
    "间隔",
    "公差",
    "参数",
    "缺失",
    "漏洞",
)

MIN_FIELD_LEN = 12
HIGH_SIMILARITY = 0.85
ROOT_VS_PROBLEM_SIMILARITY = 0.78


def _ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _contains_any(text: str, words: tuple[str, ...]) -> bool:
    return any(w.lower() in text.lower() if w.isascii() else w in text for w in words)


_STOP_BIGRAMS = {
    "问题",
    "发现",
    "存在",
    "进行",
    "出现",
    "发生",
    "导致",
    "一个",
    "我们",
    "本次",
    "现场",
    "情况",
    "需要",
    "整改",
    "不合",
    "合格",
    "本班",
    "整批",
    "生产",
    "作业",
    "相关",
    "进行",
}


def _mentions_problem(problem: str, blob: str) -> bool:
    """问题描述与措施是否有对象/故障点重叠。宁松勿紧，只拦明显跑题。"""
    if not problem.strip() or not blob.strip():
        return True

    codes = re.findall(r"[A-Za-z][A-Za-z0-9_\-]{1,}|\d+号", problem)
    if any(code in blob for code in codes):
        return True

    cjk = "".join(re.findall(r"[\u4e00-\u9fff]", problem))
    grams3 = {cjk[i : i + 3] for i in range(len(cjk) - 2)}
    if any(g in blob for g in grams3):
        return True

    grams2 = {cjk[i : i + 2] for i in range(len(cjk) - 1)} - _STOP_BIGRAMS
    hits = sum(1 for g in grams2 if g in blob)
    if len(cjk) < 3:
        return hits >= 1 or not grams2
    return hits >= 2


def hard_validate(payload: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["硬校验: 根节点必须是 JSON 对象"]

    keys = list(payload.keys())
    extra = [k for k in keys if k not in REQUIRED_KEYS]
    missing = [k for k in REQUIRED_KEYS if k not in payload]
    if missing:
        errors.append("硬校验: 缺少字段 " + "、".join(f"「{k}」" for k in missing))
    if extra:
        errors.append("硬校验: 存在非规定字段 " + "、".join(f"「{k}」" for k in extra))

    for key in REQUIRED_KEYS:
        if key not in payload:
            continue
        value = payload[key]
        if value is None:
            errors.append(f"硬校验: 「{key}」为空（null）")
            continue
        if not isinstance(value, str):
            errors.append(f"硬校验: 「{key}」必须是字符串，当前为 {type(value).__name__}")
            continue
        if not value.strip():
            errors.append(f"硬校验: 「{key}」为空字符串")
    return errors


def soft_validate(payload: dict[str, Any], problem: str | None) -> list[str]:
    errors: list[str] = []
    fields = {k: str(payload.get(k, "")).strip() for k in REQUIRED_KEYS}

    for key, text in fields.items():
        if not text:
            continue
        if len(text) < MIN_FIELD_LEN:
            errors.append(f"软校验: 「{key}」过短（少于 {MIN_FIELD_LEN} 字），内容不足以构成可执行措施")
        for pat in PLACEHOLDER_PATTERNS:
            if pat.search(text):
                errors.append(f"软校验: 「{key}」含占位符或未完成表述（匹配 {pat.pattern}）")
                break

    pairs = [
        ("纠正", "纠正措施"),
        ("纠正措施", "预防措施"),
        ("纠正", "预防措施"),
        ("根本原因", "纠正"),
        ("根本原因", "纠正措施"),
    ]
    for a, b in pairs:
        if fields[a] and fields[b] and fields[a] == fields[b]:
            errors.append(f"软校验: 「{a}」与「{b}」全文相同，未区分字段职责")
        elif fields[a] and fields[b] and _ratio(fields[a], fields[b]) >= HIGH_SIMILARITY:
            errors.append(f"软校验: 「{a}」与「{b}」高度重复，需按纠正/根因/纠正措施/预防措施分别改写")

    correction = fields["纠正"]
    root = fields["根本原因"]
    corrective = fields["纠正措施"]
    preventive = fields["预防措施"]

    if correction and not _contains_any(correction, CORRECTION_HINTS):
        errors.append(
            "软校验: 「纠正」未见立即处置用语（如隔离、标识、停机、更换、返工、封存、通知相关方），"
            "纠正应针对本次实物/现场，而不是改制度"
        )

    if corrective and not _contains_any(corrective, CORRECTIVE_HINTS):
        errors.append(
            "软校验: 「纠正措施」未见系统性对策用语（如修订SOP、防错、点检、参数、联锁、有效性验证），"
            "纠正措施应消除根本原因而非重复现场应急"
        )

    if preventive and not _contains_any(preventive, PREVENTIVE_HINTS):
        errors.append(
            "软校验: 「预防措施」未见横向展开或体系固化（如同类工序、举一反三、纳入FMEA/控制计划/审核）"
        )

    compact_root = re.sub(r"[\s。．.；;，,、]+", "", root)
    if compact_root in SHALLOW_ROOT_EXACT:
        errors.append("软校验: 「根本原因」过浅，仅归咎个人失误；应分析标准、防错、检测或管理缺失")
    if root and not _contains_any(root, ROOT_CAUSE_HINTS):
        errors.append("软校验: 「根本原因」缺少因果表述（为何发生/为何未发现），请写到标准、设备、检测或管理一层")

    if problem:
        problem_s = problem.strip()
        if problem_s and _ratio(root, problem_s) >= ROOT_VS_PROBLEM_SIMILARITY:
            errors.append("软校验: 「根本原因」与问题描述过于相似，根因不能只重复现象")

        blob = correction + root + corrective + preventive
        if not _mentions_problem(problem_s, blob):
            errors.append("软校验: 四个字段均未回扣问题描述中的关键对象/工序/故障点，措施需针对本题裁剪")

    return errors


def load_payload(file_path: str | None, raw_json: str | None, use_stdin: bool) -> Any:
    sources = [bool(file_path), bool(raw_json), use_stdin]
    if sum(sources) != 1:
        raise SystemExit("必须且只能从 --file、--json、stdin 之一读取待校验 JSON")

    if file_path:
        path = Path(file_path)
        if not path.is_file():
            raise SystemExit(f"找不到文件：{path}")
        raw = path.read_text(encoding="utf-8")
    elif raw_json:
        raw = raw_json
    else:
        raw = sys.stdin.read()

    raw = raw.strip()
    if not raw:
        raise SystemExit("硬校验: 输入为空，不是 JSON")

    # 允许误包一层 markdown 围栏
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", raw, re.S | re.I)
    if fence:
        raw = fence.group(1).strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"硬校验: 不符合 JSON 格式（{exc}）") from exc


def check(payload: Any, problem: str | None) -> tuple[bool, list[str]]:
    errors = hard_validate(payload)
    if errors:
        return False, errors
    assert isinstance(payload, dict)
    errors.extend(soft_validate(payload, problem))
    return (len(errors) == 0), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验整改措施结构化 JSON（硬校验 + 软业务校验）")
    parser.add_argument("--file", "-f", help="待校验 JSON 文件路径")
    parser.add_argument("--json", dest="json_text", help="直接传入 JSON 字符串")
    parser.add_argument("--problem", "-p", default="", help="原始问题描述，用于软校验是否跑题")
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="从 stdin 读取；若未指定 --file/--json 且 stdin 非 TTY，则默认走 stdin",
    )
    args = parser.parse_args(argv)

    use_stdin = args.stdin or (
        not args.file and not args.json_text and not sys.stdin.isatty()
    )
    try:
        payload = load_payload(args.file, args.json_text, use_stdin)
    except SystemExit as exc:
        msg = str(exc) or "硬校验: 无法读取输入"
        sys.stdout.write("FAIL\n")
        sys.stdout.write(f"- {msg}\n")
        return 1

    problem = args.problem.strip() or None
    passed, errors = check(payload, problem)
    if passed:
        sys.stdout.write("PASS\n")
        return 0

    sys.stdout.write("FAIL\n")
    for item in errors:
        sys.stdout.write(f"- {item}\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
