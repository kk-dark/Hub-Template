"""用本地标签和独立下游项目验证同步文件、模板锁和角色入口。"""

import subprocess
import sys
import unittest

import test_sync_template as fixture

PYTHON = "docs/stacks/python/README.md"
EXAMPLE = "docs/stacks/python/example.md"
QT = "docs/stacks/qt/README.md"
CHECK = "tools/check_stack.py"
PROJECT = {
    "docs/architecture.md": "项目架构\n",
    "docs/module-structure.md": "项目目录\n",
    "docs/testing-guidelines.md": "项目测试入口\n",
    "docs/project/coding-rules.md": "项目编码规则\n",
    "docs/project/testing.md": "项目测试命令\n",
}


class StackIsolation(unittest.TestCase):
    def test_project_selection_survives_template_upgrades(self):
        repo = fixture.SyncTemplate()
        self.addCleanup(repo.doCleanups)
        repo.setUp()
        # 模板夹具提供全部可选模块。运行测试的下游仓库可以没有任何模块。
        checker = fixture.SCRIPT.with_name("check_stack.py").read_text(encoding="utf-8")
        releases = {}
        for version in ("v2.0.0", "v2.1.0"):
            files = {path: f"# {path} {version}\n" for path in (PYTHON, EXAMPLE, fixture.CPP, QT)}
            repo.publish(version, {CHECK: checker, **files})
            releases[version] = files

        for name, stacks, selected, entries in (
            ("服务", ["python"], {PYTHON, EXAMPLE}, [PYTHON]),
            ("桌面", ["cpp", "qt"], {fixture.CPP, QT}, [fixture.CPP, QT]),
            ("仅协作", [], set(), []),
        ):
            with self.subTest(project=name):
                base = fixture.AFTER.copy()
                project_files = {**PROJECT, "docs/technology-stack.md": "# 项目环境\n"}
                if "cpp" in stacks:
                    project_files.update({"docs/technology-stack.md": "| C++ | C++20 |\n",
                                          ".clang-format": "Standard: c++20\n"})
                else:
                    del base[fixture.CPP]
                project = repo.project(name, {**base, **project_files}, stacks)
                repo.sync(project, "adopt", "--version", fixture.NEW)
                repo.check_lock(project, fixture.NEW, stacks, base)
                for version, files in releases.items():
                    before = fixture.snapshot(project)
                    preview = repo.sync(project, "preview", "--version", version)
                    self.assertEqual(fixture.snapshot(project), before)
                    for path in files:
                        self.assertEqual(path in preview, path in selected, preview)

                    repo.sync(project, "update", "--version", version)
                    repo.check_lock(project, version, stacks, base.keys() | {CHECK} | selected)
                    updated = fixture.snapshot(project)
                    self.assertEqual({p for p in updated if p.startswith("docs/stacks/")}, selected)
                    for path in selected:
                        self.assertEqual(updated[path][0], files[path].encode())
                    for path in project_files.keys() | {fixture.SETTINGS}:
                        self.assertEqual(updated[path], before[path])
                    result = subprocess.run(
                        [sys.executable, "-X", "utf8", "-I", project / CHECK, "--context"],
                        cwd=repo.root, env=repo.env, capture_output=True, encoding="utf-8",
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, "".join(f"{path}\n" for path in entries))
