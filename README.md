# generate_skills

本仓库提供可复用的 Agent Skill。当前包含工业整改措施生成技能 `skill-demo`。

## skill-demo

根据**问题描述**生成结构化整改措施：纠正、根本原因、纠正措施、预防措施。可选传入企业 `通用措施.json`；未传入则使用内置参考文档。

```text
skill-demo/
├── SKILL.md
├── scripts/
│   ├── Format措施.py    # 通用措施.json → Markdown（默认 stdout，可选落盘）
│   ├── check.py         # 硬校验 + 软业务校验
│   ├── clean.py         # 清理 通用措施_new.md 等临时文件
│   └── test_scripts.py
├── references/
│   └── 通用措施.md      # 内置默认参考
└── assets/
    └── 通用措施.example.json
```

### 输入

- 问题描述（必填）
- `通用措施.json`（可选）

### 输出

```json
{
    "纠正": "XXX",
    "根本原因": "XXX",
    "纠正措施": "XXX",
    "预防措施": "XXX"
}
```

### 安装

将 `skill-demo/` 复制到 Agent 可发现的技能目录，例如：

- `.agents/skills/skill-demo/`
- `.cursor/skills/skill-demo/`

技能目录名必须与 `SKILL.md` 的 `name` 字段一致（`skill-demo`）。

### 脚本自检

```bash
python3 skill-demo/scripts/test_scripts.py
```
