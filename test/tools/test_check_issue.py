"""离线校验新建 Issue 的标题、分支前缀与标签建议。"""

import json
import runpy
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/check_issue.py"
check_issue = runpy.run_path(SCRIPT)["check_issue"]


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-I", SCRIPT, *args],
        capture_output=True, encoding="utf-8",
    )


class CheckIssue(unittest.TestCase):
    def test_defaults_without_scope(self):
        for kind, branch, label in (
            ("bug", "fix", "bug"), ("feat", "feat", "enhancement"),
            ("docs", "docs", "documentation"), ("refactor", "refactor", "refactor"),
            ("perf", "perf", "performance"), ("test", "test", None),
            ("build", "build", None), ("ci", "ci", None),
            ("chore", "chore", "maintenance"), ("research", None, None),
            ("design", None, None),
        ):
            with self.subTest(kind=kind):
                self.assertEqual(check_issue(f"{kind}: 描述"), {
                    "type": kind, "scope": None, "branch": branch, "label": label,
                })

    def test_scope_and_description(self):
        self.assertEqual(check_issue("docs(导出-api): 补充示例: CSV (UTF-8)")["scope"], "导出-api")
        self.assertIsNone(check_issue("feat: A")["scope"])

    def test_template_defaults(self):
        for template, kind in (
            ("Bug提交", "bug"), ("功能建议", "feat"), ("文档更新", "docs"),
            ("维护任务", "chore"), ("技术调研", "research"), ("架构设计", "design"),
        ):
            with self.subTest(template=template):
                path = ROOT / ".github/ISSUE_TEMPLATE" / f"{template}.md"
                text = path.read_text(encoding="utf-8")
                # 议题或 PR 编号后可直接跟中文，按 ASCII 字符判断编号边界。
                self.assertNotRegex(text, r"(?a)(?:#|/(?:issues|pull)/)[1-9]\d*\b")
                self.assertTrue(text.startswith("---\n"))
                header, delimiter, body = text[4:].partition("\n---\n")
                self.assertTrue(delimiter and body.strip())
                lines = header.splitlines()
                self.assertEqual([s for s in lines if s.startswith("title:")], [f'title: "{kind}: "'])
                # 维护任务共用多个类型，模板不预设分类标签。
                label = None if kind == "chore" else check_issue(f"{kind}: 目标")["label"]
                expected = f"labels: {label}" if label else "labels: ''"
                self.assertEqual([s for s in lines if s.startswith("labels:")], [expected])

    def test_invalid_type_or_scope(self):
        for prefix in (
            "", "fix", "unknown", "[Bug]", "[Feature]", "[Doc]", "[Task]",
            "BUG", " bug", "bug!", "bug()", "bug( )",
            "bug(a b)", "bug(a\tb)", "bug((a))", "bug(（a）)", "bug(a)(b)", "bug (a)", "bug(a",
        ):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                check_issue(f"{prefix}: 描述")

    def test_invalid_separator_or_description(self):
        for title in (
            "", "bug", "[Bug] 导出失败", "bug： 描述", "bug : 描述", "bug:描述", "bug:\t描述",
            "bug:  描述", "bug: ", "bug:  ", "bug: \t描述", "bug: 描述 ",
            "bug: 描述\n", "bug: 描\r述", "bug: 描\n述", "bug: 描\u2028述",
        ):
            with self.subTest(title=title), self.assertRaises(ValueError):
                check_issue(title)

    def test_cli_success(self):
        result = run_cli("bug(export): 导出 CSV 时遗漏订单")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertEqual(json.loads(result.stdout), {
            "type": "bug", "scope": "export", "branch": "fix", "label": "bug",
        })

    def test_cli_failure(self):
        for args in [(), ("fix: 报错",), ("bug: 描述", "多余参数"), ("--help",)]:
            with self.subTest(args=args):
                result = run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("Issue", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
