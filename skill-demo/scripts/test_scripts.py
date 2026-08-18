#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""skill-demo 脚本的自检：格式化、校验、清理。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
FORMAT_PY = SCRIPTS / "Format措施.py"
CHECK_PY = SCRIPTS / "check.py"
CLEAN_PY = SCRIPTS / "clean.py"
EXAMPLE_JSON = ROOT / "assets" / "通用措施.example.json"

GOOD = {
    "纠正": "立即停用该折弯机并挂禁用标识，隔离本班已折弯工件交质量全检，通知下工序截留在制品。",
    "根本原因": "折弯角度点检未覆盖液压压力漂移；设备无超限联锁，压力下降后仍继续生产；首件只检外观导致不合格流出。",
    "纠正措施": "修订该设备点检表增加压力与角度判定标准，加装超限报警联锁并纳入验收；对操作工和点检员培训并考核；连续三个班次角度全检合格作为有效性验证。",
    "预防措施": "横向展开到车间内同型号折弯设备，同步更新点检标准与联锁要求，将本失效模式纳入 FMEA 和控制计划并在过程审核中抽查。",
}

PROBLEM = "2号折弯机本班生产支架角度超差，首件外观合格但装配发现整批不合。"


def run(args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        input=stdin,
        text=True,
        capture_output=True,
        check=False,
        encoding="utf-8",
    )


def assert_true(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def test_format_stdout() -> None:
    proc = run([sys.executable, str(FORMAT_PY), str(EXAMPLE_JSON)])
    assert_true(proc.returncode == 0, proc.stderr)
    assert_true("设备点检失效" in proc.stdout, "格式化未输出分类标题")
    assert_true("### 纠正" in proc.stdout or "**纠正**" in proc.stdout, "未展开纠正章节")
    assert_true("横向" in proc.stdout, "预防措施内容丢失")


def test_format_output_file() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "通用措施_new.md"
        proc = run([sys.executable, str(FORMAT_PY), str(EXAMPLE_JSON), "-o", str(out)])
        assert_true(proc.returncode == 0, proc.stderr)
        assert_true(out.is_file(), "未落盘")
        assert_true(out.read_text(encoding="utf-8") == proc.stdout, "落盘内容应与 stdout 一致")


def test_check_pass() -> None:
    proc = run(
        [sys.executable, str(CHECK_PY), "--problem", PROBLEM],
        stdin=json.dumps(GOOD, ensure_ascii=False),
    )
    assert_true(proc.returncode == 0, proc.stdout + proc.stderr)
    assert_true(proc.stdout.startswith("PASS"), proc.stdout)


def test_check_hard_fail_missing_key() -> None:
    bad = dict(GOOD)
    del bad["预防措施"]
    proc = run([sys.executable, str(CHECK_PY)], stdin=json.dumps(bad, ensure_ascii=False))
    assert_true(proc.returncode != 0, "缺字段应 fail")
    assert_true("硬校验" in proc.stdout and "预防措施" in proc.stdout, proc.stdout)


def test_check_hard_fail_empty() -> None:
    bad = dict(GOOD)
    bad["纠正"] = "   "
    proc = run([sys.executable, str(CHECK_PY)], stdin=json.dumps(bad, ensure_ascii=False))
    assert_true(proc.returncode != 0, "空字符串应 fail")
    assert_true("硬校验" in proc.stdout, proc.stdout)


def test_check_soft_fail_placeholder() -> None:
    bad = dict(GOOD)
    bad["纠正措施"] = "修订 XXX 后验证。"
    proc = run([sys.executable, str(CHECK_PY)], stdin=json.dumps(bad, ensure_ascii=False))
    assert_true(proc.returncode != 0, "占位符应 fail")
    assert_true("软校验" in proc.stdout, proc.stdout)


def test_check_hard_fail_extra_key() -> None:
    bad = dict(GOOD)
    bad["责任人"] = "张三"
    proc = run([sys.executable, str(CHECK_PY)], stdin=json.dumps(bad, ensure_ascii=False))
    assert_true(proc.returncode != 0, "多余字段应 fail")
    assert_true("非规定字段" in proc.stdout, proc.stdout)


def test_check_soft_fail_duplicate_fields() -> None:
    bad = dict(GOOD)
    bad["预防措施"] = bad["纠正措施"]
    proc = run([sys.executable, str(CHECK_PY)], stdin=json.dumps(bad, ensure_ascii=False))
    assert_true(proc.returncode != 0, "纠正措施与预防措施相同应 fail")
    assert_true("软校验" in proc.stdout, proc.stdout)


def test_check_invalid_json() -> None:
    proc = run([sys.executable, str(CHECK_PY)], stdin="{not json")
    assert_true(proc.returncode != 0, "非法 JSON 应 fail")
    assert_true("JSON" in proc.stdout, proc.stdout)


def test_clean_removes_temp_and_keeps_reference() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        skill_root = Path(tmp)
        (skill_root / "references").mkdir()
        (skill_root / "scripts").mkdir()
        ref = skill_root / "references" / "通用措施.md"
        ref.write_text("keep", encoding="utf-8")
        temp = skill_root / "通用措施_new.md"
        temp.write_text("drop", encoding="utf-8")
        extra = skill_root / "措施_new.md"
        extra.write_text("drop2", encoding="utf-8")
        proc = run(
            [
                sys.executable,
                str(CLEAN_PY),
                "--skill-root",
                str(skill_root),
            ]
        )
        assert_true(proc.returncode == 0, proc.stderr)
        assert_true(not temp.exists(), "未删除 通用措施_new.md")
        assert_true(not extra.exists(), "未删除 措施_new.md")
        assert_true(ref.exists() and ref.read_text(encoding="utf-8") == "keep", "误删内置参考")


def main() -> int:
    tests = [
        test_format_stdout,
        test_format_output_file,
        test_check_pass,
        test_check_hard_fail_missing_key,
        test_check_hard_fail_empty,
        test_check_hard_fail_extra_key,
        test_check_soft_fail_placeholder,
        test_check_soft_fail_duplicate_fields,
        test_check_invalid_json,
        test_clean_removes_temp_and_keeps_reference,
    ]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"ok  {fn.__name__}")
        except Exception as exc:  # noqa: BLE001 — 自检需捕获全部失败
            failed += 1
            print(f"FAIL {fn.__name__}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
