"""校验 Agent 新建的 Issue 标题，输出类型、范围、默认分支前缀和建议标签。"""

import json
import re
import sys

# 每种 Issue 类型的默认分支前缀和建议标签。
DEFAULTS = {
    "bug": ("fix", "bug"),
    "feat": ("feat", "enhancement"),
    "docs": ("docs", "documentation"),
    "refactor": ("refactor", "refactor"),
    "perf": ("perf", "performance"),
    "test": ("test", None),
    "build": ("build", None),
    "ci": ("ci", None),
    "chore": ("chore", "maintenance"),
    "research": (None, None),
    "design": (None, None),
}


def check_issue(title):
    match = re.match(r"([a-z]+)(?:\(([^\s()（）]+)\))?: ", title)
    if not match:
        raise ValueError(
            "Issue 标题应为 type(scope): 描述 或 type: 描述，"
            "scope 如填写须为不含空白和括号的模块名，英文冒号后加一个普通空格"
        )
    kind, scope = match.groups()
    if kind not in DEFAULTS:
        raise ValueError(f"Issue 类型仅支持 {', '.join(DEFAULTS)}")
    description = title[match.end():]
    if len(description.splitlines()) != 1 or description != description.strip():
        raise ValueError("Issue 描述必须为非空单行，首尾不能有空白")
    branch, label = DEFAULTS[kind]
    return {"type": kind, "scope": scope, "branch": branch, "label": label}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit('用法：python -X utf8 -I tools/check_issue.py "Issue 标题"')
    try:
        result = check_issue(sys.argv[1])
    except ValueError as exc:
        raise SystemExit(f"STOP  {exc}") from exc
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
