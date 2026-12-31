"""在隔离的项目副本中验证规范选择和 CI 使用的 C++ 标准。"""

import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools/check_stack.py"
check_stack = runpy.run_path(SCRIPT)["check_stack"]
SETTINGS = "docs/project/settings.toml"
BASELINE = "docs/technology-stack.md"


class CheckStack(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in ("architecture", "module-structure", "testing-guidelines",
                     "project/agent-rules", "project/coding-rules", "project/testing"):
            self.write(f"docs/{name}.md", f"# {name}\n")
        self.write(SETTINGS, '[stacks]\nenabled = ["cpp", "qt", "cmake"]\n')
        for name in ("cpp", "qt", "cmake"):
            self.write(f"docs/stacks/{name}/README.md", f"# {name}\n")
        self.set_versions("17", "5.15.2")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def set_versions(self, standard, qt):
        self.write(BASELINE, "| 技术 | 版本 |\n| --- | --- |\n"
                   f"| C++ | C++{standard} |\n| Qt | {qt} |\n")
        self.write(".clang-format", f"Standard: c++{standard}\n")

    def run_cli(self, *args):
        script = self.root / "tools/check_stack.py"
        script.parent.mkdir(exist_ok=True)
        shutil.copyfile(SCRIPT, script)
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-I", script, *args],
            capture_output=True, encoding="utf-8",
        )

    def test_cli_uses_project_versions(self):
        for standard, qt in (("17", "5.15.2"), ("20", "6.8")):
            with self.subTest(standard=standard, qt=qt):
                self.set_versions(standard, qt)
                result = self.run_cli("--cpp-standard")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, f"c++{standard}\n")
                self.assertEqual(result.stderr, "")

    def test_context_lists_only_selected_entries_in_project_order(self):
        self.write("docs/stacks/python/README.md", "# Python\n")
        self.write(SETTINGS, 'stacks.enabled = ["python", "cpp", "qt"]')
        result = self.run_cli("--context")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "docs/stacks/python/README.md\n"
                         "docs/stacks/cpp/README.md\ndocs/stacks/qt/README.md\n")
        self.assertEqual(result.stderr, "")

    def test_context_ignores_installed_modules_when_none_selected(self):
        self.write(SETTINGS, "stacks.enabled = []")
        result = self.run_cli("--context")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "")

    def test_invalid_context_does_not_emit_partial_entries(self):
        self.write(SETTINGS, 'stacks.enabled = ["cpp", "python"]')
        result = self.run_cli("--context")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("docs/stacks/python/README.md", result.stderr)

    def test_cpp_only_ignores_disabled_modules_and_comments(self):
        self.write(SETTINGS, '[stacks]\nenabled = ["cpp"]')
        (self.root / "docs/stacks/qt/README.md").unlink()
        self.write(BASELINE, "| C++ | C++20 |")
        self.write(".clang-format", "# Standard: c++17\nStandard: c++20  # 当前项目\n")
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS", result.stdout)

    def test_without_cpp_skips_cpp_files_and_emits_nothing(self):
        (self.root / ".clang-format").unlink()
        (self.root / "docs/stacks/cpp/README.md").unlink()
        self.write(BASELINE, "# 项目依赖\n")
        self.write("docs/stacks/python-web/README.md", "# Web\n")
        for enabled in ('["python-web"]', '["cmake"]', "[]"):
            with self.subTest(enabled=enabled):
                self.write(SETTINGS, f"[stacks]\nenabled = {enabled}")
                result = self.run_cli("--cpp-standard")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, "")

    def test_cli_rejects_mismatch_without_emitting_a_flag(self):
        self.write(".clang-format", "Standard: c++20")
        for args in ((), ("--cpp-standard",), ("--context",)):
            with self.subTest(args=args):
                result = self.run_cli(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn(".clang-format", result.stderr)
                self.assertIn("c++17", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_requires_nonempty_files(self):
        for name in (
            SETTINGS, BASELINE, "docs/architecture.md", "docs/module-structure.md",
            "docs/testing-guidelines.md", "docs/project/agent-rules.md",
            "docs/project/coding-rules.md", "docs/project/testing.md",
            "docs/stacks/qt/README.md", ".clang-format",
        ):
            path = self.root / name
            original = path.read_bytes()
            with self.subTest(name=name):
                path.unlink()
                with self.assertRaises(ValueError) as error:
                    check_stack(self.root)
                self.assertIn(name, str(error.exception))
                self.write(name, " \t\n")
                with self.assertRaises(ValueError) as error:
                    check_stack(self.root)
                self.assertIn(name, str(error.exception))
            path.write_bytes(original)

    def test_rejects_invalid_settings(self):
        for text in (
            "[stacks", "[other]", "stacks = 1", "[stacks]", 'stacks.enabled = "cpp"',
            'stacks.enabled = ["cpp", 1]', "stacks.enabled = [[]]",
            'stacks.enabled = ["cpp", "cpp"]', 'stacks.enabled = ["qt"]',
            'stacks.enabled = [""]', 'stacks.enabled = ["../project"]',
            'stacks.enabled = ["cpp/../qt"]', 'stacks.enabled = ["CPP"]',
        ):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "settings.toml"):
                self.write(SETTINGS, text)
                check_stack(self.root)

    def test_new_stack_requires_an_entry(self):
        self.write(SETTINGS, 'stacks.enabled = ["rust"]')
        with self.assertRaisesRegex(ValueError, "docs/stacks/rust/README.md"):
            check_stack(self.root)

    def test_doxygen_pages_is_optional_and_must_be_boolean(self):
        self.write(SETTINGS, '[stacks]\nenabled = ["cpp"]\n[release]\ndoxygen_pages = false\n')
        check_stack(self.root)
        for value in ('"false"', "0", "[]"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "doxygen_pages"):
                self.write(SETTINGS, f'[stacks]\nenabled = ["cpp"]\n[release]\ndoxygen_pages = {value}\n')
                check_stack(self.root)

    def test_pages_requires_explicit_opt_in_and_cpp(self):
        for setting, expected in (("", "false"), ("false", "false"), ("true", "true")):
            with self.subTest(setting=setting):
                release = f"release.doxygen_pages = {setting}\n" if setting else ""
                self.write(SETTINGS, release + 'stacks.enabled = ["cpp"]\n')
                result = self.run_cli("--doxygen-pages")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected + "\n")
        self.write(SETTINGS, "release.doxygen_pages = true\nstacks.enabled = []")
        result = self.run_cli("--doxygen-pages")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cpp", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_rejects_ambiguous_or_unsafe_cpp_versions(self):
        for text in (
            "| Qt | 6 |", "| C++ | C++17 |\n| C++ | C++20 |", "| C++ | C++17 | 其他 |",
            "| C++ | C++１７ |", "| C++ | C++17 -DOTHER |", "| C++ | latest |",
        ):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, BASELINE):
                self.write(BASELINE, text)
                check_stack(self.root)

    def test_requires_one_explicit_format_standard(self):
        for text in (
            "# Standard: c++17", "Standard: c++17\nStandard: c++17",
            "Standard: c++17\nStandard: Auto", "Standard: c++17 -DOTHER", "Standard:c++17",
        ):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, ".clang-format"):
                self.write(".clang-format", text)
                check_stack(self.root)
