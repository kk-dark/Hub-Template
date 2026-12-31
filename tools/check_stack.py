"""离线检查项目文档、启用的技术栈规范和 C++ 标准。需要 Python 3.11+。"""

import argparse
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = "docs/project/settings.toml"
BASELINE = "docs/technology-stack.md"
PROJECT_DOCS = (
    "docs/architecture.md", "docs/module-structure.md", "docs/testing-guidelines.md",
    "docs/project/agent-rules.md", "docs/project/coding-rules.md", "docs/project/testing.md",
)


def read_required(root, name):
    path = root / name
    if not path.resolve().is_relative_to(root) or not path.is_file():
        raise ValueError(f"项目内缺少文件 {name}")
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise ValueError(f"{name} 不能为空")
    return text


def enabled_stacks(settings):
    stacks = settings.get("stacks")
    enabled = stacks.get("enabled") if isinstance(stacks, dict) else None
    if not isinstance(enabled, list):
        raise ValueError(f"{SETTINGS} 的 stacks.enabled 必须是数组，无启用项时填 []")
    for name in enabled:
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", name):
            raise ValueError(f"{SETTINGS} 的模块名须以小写字母开头，只含小写字母、数字、下划线或连字符")
    if len(set(enabled)) != len(enabled):
        raise ValueError(f"{SETTINGS} 的 stacks.enabled 存在重复模块")
    if "qt" in enabled and "cpp" not in enabled:
        raise ValueError(f"{SETTINGS} 启用 qt 时还须启用 cpp")
    return enabled


def check_cpp_standard(root, baseline):
    rows = re.findall(r"^[ \t]*\|[ \t]*C\+\+[ \t]*\|(.*)$", baseline, re.M)
    match = re.fullmatch(r"\s*C\+\+([0-9]{2})\s*\|\s*", rows[0]) if len(rows) == 1 else None
    if not match:
        raise ValueError(f"{BASELINE} 须有唯一的两列 C++ 版本行，格式为 | C++ | C++NN |，NN 为两位数字")
    standard = f"c++{match[1]}"
    config = read_required(root, ".clang-format")
    values = re.findall(r"^[ \t]*Standard[ \t]*:(.*)$", config, re.M)
    expected = r"[ \t]+" + re.escape(standard) + r"(\s+#.*)?\s*"
    if len(values) != 1 or not re.fullmatch(expected, values[0]):
        raise ValueError(f".clang-format 须与 {BASELINE} 一致，且仅有一行 Standard: {standard}")
    return standard


def validate_project(root):
    root = root.resolve()
    try:
        settings = tomllib.loads(read_required(root, SETTINGS))
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{SETTINGS} 解析失败，{exc}") from exc
    release = settings.get("release", {})
    if not isinstance(release, dict) or (
        "doxygen_pages" in release and type(release["doxygen_pages"]) is not bool
    ):
        raise ValueError(f"{SETTINGS} 的 release.doxygen_pages 必须为布尔值")
    enabled = enabled_stacks(settings)
    pages = release.get("doxygen_pages", False)
    if pages and "cpp" not in enabled:
        raise ValueError(f"{SETTINGS} 启用 release.doxygen_pages 时还须启用 cpp")
    for name in PROJECT_DOCS:
        read_required(root, name)
    entries = [f"docs/stacks/{name}/README.md" for name in enabled]
    for entry in entries:
        read_required(root, entry)
    baseline = read_required(root, BASELINE)
    standard = check_cpp_standard(root, baseline) if "cpp" in enabled else ""
    return standard, pages, entries


def check_stack(root):
    """保留原有调用方使用的两个返回值。"""
    standard, pages, _ = validate_project(root)
    return standard, pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cpp-standard", action="store_true", help="只输出 C++ 标准，未启用 cpp 时无输出")
    mode.add_argument("--doxygen-pages", action="store_true", help="输出 Doxygen Pages 是否启用")
    mode.add_argument("--context", action="store_true", help="按配置顺序逐行输出已启用模块的规范入口")
    args = parser.parse_args()
    try:
        standard, pages, entries = validate_project(ROOT)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"FAIL  {exc}") from exc
    if args.context:
        for entry in entries:
            print(entry)
    elif args.doxygen_pages:
        print("true" if pages else "false")
    elif not args.cpp_standard:
        print("PASS  项目文档和技术栈配置校验通过")
    elif standard:
        print(standard)
