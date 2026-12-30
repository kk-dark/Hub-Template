"""验证写入范围、并发改动和中途失败时的恢复。"""

import os
import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

Workspace = runpy.run_path(Path(__file__).resolve().parents[2] / "tools/sync_workspace.py")["Workspace"]


class TestWorkspace(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.work = Workspace(self.project)

    def test_rejects_unsafe_paths_and_special_files(self):
        for name in ("../out", "docs/../out", "/tmp/foo", "C:foo", "docs\\file", "docs/aux.md",
                     "docs/.GiT/config", "docs/file.", "docs/f:stream", "tools//x"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.work.read(name)
        (self.project / "docs").mkdir()
        with self.assertRaises(ValueError):
            self.work.read("docs")

    def test_refuses_redirected_parent(self):
        try:
            (self.project / "docs").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("当前环境不允许创建目录链接")
        with self.assertRaises(ValueError):
            self.work.read("docs/example.md")

    def test_changed_after_planning(self):
        self.work.read("a")
        self.work.read("b")
        (self.project / "b").write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "b"):
            self.work.apply({"a": b"first", "b": b"second"})
        self.assertFalse((self.project / "a").exists())
        self.assertEqual((self.project / "b").read_bytes(), b"other")

    def test_restores_files_and_lock_on_failure(self):
        lock = ".hub-template.lock.json"
        initial = {"edited": b"old\r\n", "deleted": b"original", lock: b"previous"}
        for name, content in initial.items():
            (self.project / name).write_bytes(content)
        changes = {"edited": b"new", "deleted": None, "dir/new": b"new", lock: b"next"}
        for name in changes:
            self.work.read(name)
        replace = os.replace

        def fail_on_lock(src, dest):
            if Path(dest).name == lock:
                raise OSError("lock unavailable")
            replace(src, dest)

        with patch("os.replace", side_effect=fail_on_lock), self.assertRaisesRegex(OSError, "lock unavailable"):
            self.work.apply(changes)
        self.assertEqual({p.name: p.read_bytes() for p in self.project.iterdir()}, initial)
