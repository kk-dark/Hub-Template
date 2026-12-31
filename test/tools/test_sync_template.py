"""通过本地 Git 标签验证无共同历史的项目接入和更新。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "tools/sync_template.py"
with patch.object(sys, "path", [str(SCRIPT.parent), *sys.path]), patch.object(sys, "dont_write_bytecode", True):
    import sync_template

LOCK = ".hub-template.lock.json"
SETTINGS = "docs/project/settings.toml"
CPP = "docs/stacks/cpp/README.md"
OLD, NEW = "v1.9.0", "v1.10.0"
COMMON = {"CONTRIBUTING.md": "贡献指南\n", "VERSIONING.md": "版本规则\n"}
BEFORE = {
    **COMMON,
    "AGENTS.md": "旧入口\n\n## 验证\n\n通用说明\n",
    "docs/agent-old.md": "协作流程\n",
    "docs/diagrams/old.mmd": "flowchart LR\nA --> B\n",
    "tools/check_example.py": "print(1)\n",
    CPP: "C++ 旧规范\n",
}
AFTER = {
    **COMMON,
    "AGENTS.md": "新入口\n\n## 验证\n\n通用说明\n",
    "docs/agent-new.md": BEFORE["docs/agent-old.md"],
    "docs/agent-extra.md": "新增规则\n",
    "tools/check_example.py": "print(2)\n",
    CPP: "C++ 新规范\n",
}
LOCAL = {
    "README.md": "项目简介\n",
    "docs/project/agent-rules.md": "项目边界\n",
    "docs/adr/0001-local.md": "本地决策\n",
    ".codex/config.toml": 'model = "local"\n',
    ".github/workflows/local.yml": "name: local\n",
    "package.json": '{"version":"3.0.0"}\n',
}


def write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def snapshot(root):
    # 只读操作也不能用相同内容重写已有文件。
    return {
        p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in root.rglob("*") if p.is_file()
    }


class SyncTemplate(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "模板"
        self.source.mkdir()
        # 隔离调用者的 Git 工作树、提交钩子和换行设置。
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="")
        self.git("init", "-q")
        write(self.source, {SETTINGS: '[stacks]\nenabled = ["cpp"]\n'})
        self.publish(OLD, BEFORE)
        for path in BEFORE.keys() - AFTER.keys():
            (self.source / path).unlink()
        self.publish(NEW, AFTER)

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
             "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
            cwd=self.source, env=self.env, encoding="utf-8", stderr=subprocess.PIPE,
        ).strip()

    def publish(self, version, files):
        write(self.source, {name: f"模板 {version}\n" for name in LOCAL})
        write(self.source, files)
        self.git("add", "-A")
        self.git("commit", "-qm", version)
        self.git("tag", version)

    def project(self, name, files, stacks=()):
        root = self.root / name
        write(root, {**LOCAL, **files, SETTINGS: f"[stacks]\nenabled = {json.dumps(stacks)}\n"})
        return root

    def sync(self, project, command, *args, success=True):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-I", SCRIPT, command,
             "--source", self.source, "--project", project, *args],
            cwd=self.root, env=self.env, capture_output=True, encoding="utf-8",
        )
        report = result.stdout + result.stderr
        self.assertNotIn("Traceback", report)
        self.assertEqual(result.returncode == 0, success, report)
        return report

    def build_plan(self, project, version=None, **options):
        with patch.object(os, "environ", self.env), redirect_stdout(None):
            source = sync_template.Source(self.source)
            work = sync_template.Workspace(project)
            return sync_template.build_plan(source, work, version, **options)

    def check_lock(self, project, version, stacks, files):
        lock = json.loads((project / LOCK).read_text(encoding="utf-8"))
        self.assertEqual(lock["version"], version)
        self.assertTrue(lock["source"])
        self.assertNotIn(self.root.name, str(lock["source"]))
        self.assertEqual(lock["commit"], self.git("rev-parse", version))
        self.assertEqual(lock["stacks"], stacks)
        blobs = {}
        for line in self.git("ls-tree", "-r", version).splitlines():
            _, _, oid, path = line.split(maxsplit=3)
            if path in files:
                blobs[path] = oid
        self.assertEqual(lock["files"], blobs)

    def test_plan_identifies_unlocked_baseline_without_writing(self):
        project = self.project("首次同步", BEFORE, ["cpp"])
        original = snapshot(project)
        base, target, changes = self.build_plan(project, allow_adopt=True)
        self.assertEqual((base.version, target.version), (OLD, NEW))
        self.assertEqual(changes["AGENTS.md"], AFTER["AGENTS.md"].encode())
        self.assertIsNone(changes["docs/agent-old.md"])
        self.assertEqual(changes["docs/agent-new.md"], AFTER["docs/agent-new.md"].encode())
        self.assertEqual(json.loads(changes[LOCK])["commit"], self.git("rev-parse", NEW))
        self.assertEqual(snapshot(project), original)

    def test_plan_requires_confirmed_baseline_for_mixed_evidence(self):
        name = "tools/check_example.py"
        project = self.project("混合版本", {**BEFORE, name: AFTER[name]})
        original = snapshot(project)
        with self.assertRaisesRegex(ValueError, "历史来源不确定"):
            self.build_plan(project, NEW, allow_adopt=True)
        base, target, changes = self.build_plan(project, NEW, allow_adopt=True, from_version=OLD)
        self.assertEqual((base.version, target.version), (OLD, NEW))
        self.assertNotIn(name, changes)
        self.assertEqual(snapshot(project), original)

    def test_plan_never_replaces_locked_baseline_with_from_version(self):
        project = self.project("已有锁", AFTER)
        self.sync(project, "adopt", "--version", NEW)
        original = snapshot(project)
        with self.assertRaisesRegex(ValueError, LOCK):
            self.build_plan(project, NEW, allow_adopt=True, from_version=OLD)
        _, _, changes = self.build_plan(project, NEW, allow_adopt=True, from_version=NEW)
        self.assertEqual(changes, {})
        self.assertEqual(snapshot(project), original)

    def test_unlocked_current_version_is_opt_in_and_only_plans_lock(self):
        project = self.project("尚未接入", AFTER)
        original = snapshot(project)
        for command in ("check", "preview", "update"):
            with self.subTest(command=command):
                self.assertIn(f"缺少 {LOCK}", self.sync(project, command, success=False))
        with self.assertRaisesRegex(ValueError, LOCK):
            self.build_plan(project, NEW, from_version=NEW)
        _, _, changes = self.build_plan(project, NEW, allow_adopt=True)
        self.assertEqual(set(changes), {LOCK})
        self.assertEqual(json.loads(changes[LOCK])["version"], NEW)
        self.assertEqual(snapshot(project), original)

    def test_unlocked_plan_stops_on_conflict_or_missing_project_input(self):
        for name, edits in (("冲突", {"tools/check_example.py": "print(3)\n"}),
                            ("缺项", {"docs/project/agent-rules.md": ""})):
            with self.subTest(project=name):
                project = self.project(name, BEFORE)
                write(project, edits)
                original = snapshot(project)
                with self.assertRaisesRegex(ValueError, "本次未写入"):
                    self.build_plan(project, NEW, allow_adopt=True)
                self.assertEqual(snapshot(project), original)

    def test_adopt_preview_and_update_independent_projects(self):
        for name, stacks in (("桌面 应用", ["cpp"]), ("服务", [])):
            with self.subTest(project=name):
                before, after = BEFORE.copy(), AFTER.copy()
                if not stacks:
                    del before[CPP], after[CPP]
                for files, path in ((before, "docs/agent-old.md"), (after, "docs/agent-new.md")):
                    files["AGENTS.md"] = files["AGENTS.md"].replace("通用说明", "项目说明")
                    files[path] += "项目定制\n"
                project = self.project(name, before, stacks)
                original = snapshot(project)
                self.sync(project, "adopt")
                self.check_lock(project, OLD, stacks, before)
                adopted = snapshot(project)
                self.assertEqual(original, {k: v for k, v in adopted.items() if k != LOCK})

                for command in ("check", "preview"):
                    report = self.sync(project, command)
                    self.assertIn("AGENTS.md", report)
                    if command == "preview":
                        self.assertIn("-旧入口", report)
                        self.assertIn("+新入口", report)
                    self.assertEqual(snapshot(project), adopted)

                self.sync(project, "update")
                self.check_lock(project, NEW, stacks, after)
                updated = snapshot(project)
                preserved = {k: v for k, v in original.items() if k not in before}
                self.assertEqual(updated.keys(), preserved.keys() | after.keys() | {LOCK})
                for path in preserved:
                    self.assertEqual(updated[path], preserved[path], path)
                for path, text in after.items():
                    self.assertEqual(updated[path][0], text.encode("utf-8"), path)
                self.sync(project, "update")
                self.assertEqual(snapshot(project), updated)

    def test_uncertain_origin_requires_explicit_version(self):
        mixed = {**COMMON, "AGENTS.md": BEFORE["AGENTS.md"], "tools/check_example.py": AFTER["tools/check_example.py"]}
        for name, evidence in (("并列", COMMON), ("不足", {"AGENTS.md": BEFORE["AGENTS.md"]}), ("混合", mixed)):
            with self.subTest(project=name):
                project = self.project(name, evidence)
                original = snapshot(project)
                report = self.sync(project, "adopt", success=False)
                self.assertIn(OLD, report)
                if evidence == COMMON:
                    self.assertIn(NEW, report)
                self.assertEqual(snapshot(project), original)
                self.sync(project, "adopt", "--version", OLD)
                adopted = snapshot(project)
                self.assertEqual(json.loads(adopted.pop(LOCK)[0])["version"], OLD)
                self.assertEqual(adopted, original)

    def test_conflict_leaves_entire_project_and_lock_unchanged(self):
        project = self.project("冲突", BEFORE, ["cpp"])
        self.sync(project, "adopt")
        write(project, {"tools/check_example.py": "print(3)\n"})
        original = snapshot(project)
        report = self.sync(project, "update", success=False)
        self.assertIn("tools/check_example.py", report)
        self.assertEqual(snapshot(project), original)

    def test_new_setting_requires_project_input(self):
        project = self.project("缺少配置", BEFORE, ["cpp"])
        self.sync(project, "adopt")
        settings = '[stacks]\nenabled = ["cpp"]\n[github]\nbase_branch = "main"\n'
        self.publish("v2.0.0", {SETTINGS: settings})
        original = snapshot(project)
        for command in ("check", "preview", "update"):
            with self.subTest(command=command):
                report = self.sync(project, command, success=False)
                self.assertIn("github.base_branch", report)
                self.assertEqual(snapshot(project), original)

    def test_old_project_must_choose_modules_before_locking(self):
        project = self.project("旧版", BEFORE)
        (project / SETTINGS).unlink()
        original = snapshot(project)
        self.assertIn("stacks.enabled", self.sync(project, "adopt", success=False))
        self.assertEqual(snapshot(project), original)

    def test_incomplete_jobs_and_missing_module_entry_stop_update(self):
        project = self.project("必填信息", BEFORE, ["cpp"])
        self.sync(project, "adopt")
        settings = '[stacks]\nenabled=["cpp"]\n[github]\nbase_branch="main"\nrequired_jobs=[{workflow="ci"'
        self.publish("v2.0.0", {SETTINGS: settings + ', job="test"}]\n', CPP: BEFORE[CPP]})
        write(project, {SETTINGS: settings + "}]\n"})
        (project / CPP).unlink()
        original = snapshot(project)
        report = self.sync(project, "update", success=False)
        self.assertIn("required_jobs", report)
        self.assertIn(CPP, report)
        self.assertEqual(snapshot(project), original)

    def test_rename_collision_and_tampered_baseline_are_read_only(self):
        project = self.project("冲突改名", BEFORE, ["cpp"])
        self.sync(project, "adopt")
        write(project, {"docs/agent-new.md": "待保留\n"})
        original = snapshot(project)
        self.assertIn("docs/agent-new.md", self.sync(project, "update", success=False))
        self.assertEqual(snapshot(project), original)
        record = json.loads(original[LOCK][0])
        record["files"]["README.md"] = record["files"]["AGENTS.md"]
        write(project, {LOCK: json.dumps(record)})
        original = snapshot(project)
        self.assertIn(LOCK, self.sync(project, "update", success=False))
        self.assertEqual(snapshot(project), original)

    def test_selection_changes_do_not_overwrite_or_remove_modules(self):
        project = self.project("变更模块", BEFORE, ["cpp"])
        self.sync(project, "adopt")
        write(project, {SETTINGS: "[stacks]\nenabled=[]\n", CPP: "本地保留\n"})
        self.sync(project, "update")
        original = snapshot(project)
        self.assertEqual(original[CPP][0], "本地保留\n".encode())
        self.assertNotIn(CPP, json.loads(original[LOCK][0])["files"])
        write(project, {SETTINGS: '[stacks]\nenabled=["cpp"]\n'})
        original = snapshot(project)
        self.assertIn(CPP, self.sync(project, "update", success=False))
        self.assertEqual(snapshot(project), original)

    def test_no_downgrade_and_no_replaced_tags(self):
        project = self.project("锁定", AFTER, ["cpp"])
        self.sync(project, "adopt", "--version", NEW)
        original = snapshot(project)
        self.sync(project, "update", "--version", OLD, success=False)
        self.git("tag", "-f", NEW, OLD)
        self.sync(project, "update", success=False)
        self.assertEqual(snapshot(project), original)

    def test_legacy_cpp_table_must_be_migrated_by_project(self):
        baseline = "docs/technology-stack.md"
        project = self.project("旧技术栈", BEFORE, ["cpp"])
        write(project, {baseline: "| 编程语言 | C++17 | 说明 |\n", ".clang-format": "Standard: c++17\n"})
        self.sync(project, "adopt")
        self.publish("v2.0.0", {baseline: "| C++ | C++20 |\n", "tools/check_stack.py": "# demo\n"})
        original = snapshot(project)
        self.assertIn(baseline, self.sync(project, "update", success=False))
        self.assertEqual(snapshot(project), original)
        write(project, {baseline: "| C++ | C++17 |\n"})
        self.sync(project, "update")
        self.assertEqual((project / baseline).read_bytes(), b"| C++ | C++17 |\n")

    def test_rename_out_of_scope_preserves_the_original(self):
        project = self.project("移交维护", AFTER)
        self.sync(project, "adopt", "--version", NEW)
        old = "docs/agent-extra.md"
        dest = "docs/project/extra.md"
        (self.source / old).unlink()
        self.publish("v2.0.0", {dest: AFTER[old]})
        original = snapshot(project)
        report = self.sync(project, "update")
        self.assertIn("保留原路径", report)
        updated = snapshot(project)
        self.assertEqual(updated[old], original[old])
        self.assertNotIn(dest, updated)
        self.assertNotIn(old, json.loads(updated[LOCK][0])["files"])

    def test_executable_mode_in_scope_stops_update(self):
        project = self.project("可执行文件", AFTER)
        self.sync(project, "adopt", "--version", NEW)
        original = snapshot(project)
        name = "tools/check_example.py"
        self.git("update-index", "--chmod=+x", name)
        self.git("commit", "-qm", "executable")
        self.git("tag", "v2.0.0")
        self.assertIn(name, self.sync(project, "update", success=False))
        self.assertEqual(snapshot(project), original)


if __name__ == "__main__":
    unittest.main()
