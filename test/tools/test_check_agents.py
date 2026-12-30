"""用临时项目离线核对角色约束和文档链接。"""

import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPT = runpy.run_path(Path(__file__).resolve().parents[2] / "tools/check_agents.py")
check_roles = SCRIPT["check_roles"]
check_links = SCRIPT["check_links"]


class CheckRoles(unittest.TestCase):
    def setUp(self):
        self.codex = Path(self.enterContext(TemporaryDirectory())) / ".codex"
        (self.codex / "agents").mkdir(parents=True)
        self.config = self.codex / "config.toml"
        self.registration = "[agents]\nenabled = true\nmax_concurrent_threads_per_session = 6\n"
        for name in ("implementer", "verifier", "researcher", "reviewer"):
            relative = f"agents/{name}.toml"
            self.registration += f'[agents.{name}]\nconfig_file = "{relative}"\n'
            (self.codex / relative).write_text(
                f'name = "{name}"\ndescription = "角色"\ndeveloper_instructions = "只读"\n',
                encoding="utf-8",
            )
        self.config.write_text(self.registration, encoding="utf-8")
        self.reviewer = self.codex / "agents/reviewer.toml"

    def test_project_can_inherit_or_override_effort(self):
        check_roles(self.codex)
        with self.reviewer.open("a", encoding="utf-8") as role:
            role.write('model_reasoning_effort = "low"\n')
        check_roles(self.codex)

    def test_invalid_concurrency(self):
        for limit in ("0", "-1", "true", '"4"', "1.5"):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.config.write_text(self.registration.replace("= 6", f"= {limit}"), encoding="utf-8")
                check_roles(self.codex)

    def test_invalid_effort(self):
        text = self.reviewer.read_text(encoding="utf-8")
        for value in ("true", '""', '"  "', '"low high"', "5"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.reviewer.write_text(text + f"model_reasoning_effort = {value}\n", encoding="utf-8")
                check_roles(self.codex)

    def test_invalid_project_effort(self):
        self.config.write_text("model_reasoning_effort = 1\n" + self.registration, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "config.toml"):
            check_roles(self.codex)

    def test_mismatched_registration(self):
        self.reviewer.unlink()
        with self.assertRaisesRegex(ValueError, "reviewer"):
            check_roles(self.codex)


class CheckLinks(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for name in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "VERSIONING.md"):
            (self.root / name).touch()
        self.guide = self.root / "docs/stacks/sample/guide.md"
        self.guide.parent.mkdir(parents=True)
        self.guide.write_text("[版本](../../../VERSIONING.md#规则)\n", encoding="utf-8")

    def test_skip_only_generated_api(self):
        generated = self.root / "docs/api/html/generated.md"
        generated.parent.mkdir(parents=True)
        generated.write_text("[生成物](missing.md)", encoding="utf-8")
        check_links(self.root)
        for path in (self.guide, self.guide.parent / "api/index.md", self.root / "VERSIONING.md"):
            with self.subTest(document=path):
                path.parent.mkdir(exist_ok=True)
                path.write_text("[失效](missing.md)", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "missing.md"):
                    check_links(self.root)
                path.write_text("", encoding="utf-8")
