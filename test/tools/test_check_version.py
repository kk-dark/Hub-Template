"""用隔离版本文件及 Git 仓库覆盖 PR 与标签检查。"""

import json
import runpy
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPT = runpy.run_path(Path(__file__).resolve().parents[2] / "tools/check_version.py")
check_increment = SCRIPT["check_increment"]
check_version = SCRIPT["check_version"]


class CheckVersion(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.settings = self.root / "docs/project/settings.toml"
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text("release.version_docs = true", encoding="utf-8")

    def metadata(self, version, lock=None, package=None):
        (self.root / "package.json").write_text(json.dumps({"version": version}), encoding="utf-8")
        data = {"version": lock or version, "packages": {"": {"version": package or version}}}
        (self.root / "package-lock.json").write_text(json.dumps(data), encoding="utf-8")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
             "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
            cwd=self.root, encoding="utf-8", stderr=subprocess.PIPE,
        ).strip()

    def commit_version(self, version):
        self.metadata(version)
        self.git("add", "package.json", "package-lock.json", "docs/project/settings.toml")
        self.git("commit", "-m", f"docs: 测试版本 {version}")
        return self.git("rev-parse", "HEAD")

    def test_valid_increments_from_latest_stable(self):
        for version in ("2.0.0", "1.11.0", "1.10.3"):
            with self.subTest(version=version):
                check_increment(version, "1.0.0", ["v1.10.2", "v1.9.9", "v2.0.0-rc.1", "other"])

    def test_invalid_increment(self):
        for version in ("1.2.3", "1.2.2", "1.2.5", "1.3.4", "2.1.0", "01.2.4", "v1.2.4",
                        "1.2", "1.2.4-rc.1", "1.2.４", None):
            with self.subTest(version=version), self.assertRaises(ValueError):
                check_increment(version, "1.2.3", [])

    def test_release_metadata(self):
        self.metadata("1.4.0")
        self.assertIn("v1.4.0", check_version(self.root, tag="v1.4.0"))
        for tag in ("1.4.0", "v1.4.1", "v1.4.0-rc.1", ""):
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, "标签"):
                check_version(self.root, tag=tag)
        for field in ("lock", "package"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "package-lock"):
                self.metadata("1.4.0", **{field: "1.3.0"})
                check_version(self.root)

    def test_independent_project_does_not_require_npm_version(self):
        self.settings.write_text("release.version_docs = false", encoding="utf-8")
        self.assertIn("SKIP", check_version(self.root))
        with self.assertRaisesRegex(ValueError, "禁止执行"):
            check_version(self.root, tag="v2.0.0")
        self.settings.write_text('release.version_docs = "false"', encoding="utf-8")
        with self.assertRaises(ValueError):
            check_version(self.root)
        self.settings.write_text("[release]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "version_docs"):
            check_version(self.root)

    def test_pr_baseline_uses_latest_stable_tag_and_rejects_reuse(self):
        self.git("init", "-q")
        base = self.commit_version("1.0.0")
        self.git("tag", "v1.1.0")
        self.git("tag", "v2.0.0-rc.1")
        self.commit_version("9.0.0")
        self.git("tag", "v9.0.0")
        self.metadata("1.0.1")
        with self.assertRaisesRegex(ValueError, "1.1.0"):
            check_version(self.root, base=base)
        self.metadata("2.0.0")
        self.assertIn("PASS", check_version(self.root, base=base))
        # 目标提交之外的标签不影响递增起点，但同名标签仍不可复用。
        self.git("tag", "v2.0.0")
        with self.assertRaisesRegex(ValueError, "已被占用"):
            check_version(self.root, base=base)

    def test_tag_is_anchored_to_the_verified_merge(self):
        self.git("init", "-q")
        release_commit = self.commit_version("1.4.0")
        self.git("tag", "-a", "v1.4.0", "-m", "release")
        self.assertIn("PASS", check_version(self.root, tag="v1.4.0", commit=release_commit))

        other_commit = self.commit_version("1.5.0")
        self.assertIn("PASS", check_version(self.root, tag="v1.4.0", commit=release_commit))
        self.git("tag", "v1.5.0", release_commit)
        with self.assertRaisesRegex(ValueError, "v1.4.0"):
            check_version(self.root, tag="v1.5.0", commit=release_commit)
        with self.assertRaisesRegex(ValueError, "合并提交"):
            check_version(self.root, tag="v1.4.0", commit=other_commit)
        with self.assertRaisesRegex(ValueError, "提交|合并提交"):
            check_version(self.root, tag="v1.4.0", commit="0" * 40)
        with self.assertRaisesRegex(ValueError, "标签"):
            check_version(self.root, tag="v1.6.0", commit=other_commit)
