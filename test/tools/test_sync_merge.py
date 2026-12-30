"""用独立内容和真实的 git merge-file 验证模板文件合并。"""

import runpy
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
merge_content = runpy.run_path(ROOT / "tools/sync_merge.py")["merge_content"]


class MergeContent(unittest.TestCase):
    def test_add_delete_and_empty_file(self):
        for base, local, target, expected in (
            (None, None, b"", b""),
            (None, None, b"new\r\n", b"new\r\n"),
            (None, b"local", None, b"local"),
            (None, b"same\r\n", b"same\n", b"same\r\n"),
            (b"", b"", None, None),
            (b"old\n", b"old\r\n", None, None),
            (b"old\n", None, b"old\r\n", None),
            (b"old\n", None, None, None),
            (b"old\n", b"", b"old\n", b""),
        ):
            with self.subTest(base=base, local=local, target=target):
                self.assertEqual(merge_content(base, local, target), expected)

    def test_incompatible_additions_or_deletions(self):
        for base, local, target, reason in (
            (None, b"", b"new", "新增"),
            (b"old", None, b"", "本地删除"),
            (b"old", b"", None, "模板删除"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                merge_content(base, local, target)

    def test_one_sided_changes_keep_local_line_endings(self):
        self.assertEqual(merge_content(b"a\n", b"a\r\n", b"b\n"), b"b\r\n")
        self.assertEqual(merge_content(b"a\n", b"a\n", b"b\r\n"), b"b\n")
        self.assertEqual(merge_content(b"a\n", b"b\r\n", b"a\r\n"), b"b\r\n")
        self.assertEqual(merge_content(b"a\n", b"a\r\n", b"a"), b"a")

    def test_independent_edits_keep_utf8_and_local_crlf(self):
        base = "标题\n正文\n结尾\n".encode()
        local = "定制标题\r\n正文\r\n结尾\r\n".encode()
        target = "标题\n正文\n新结尾\n".encode()
        self.assertEqual(merge_content(base, local, target), "定制标题\r\n正文\r\n新结尾\r\n".encode())

    def test_mixed_endings_follow_local_lines_after_insertions(self):
        base = b"a\nb\nc\n"
        local = b"a\r\nb\nc\r\n"
        target = b"a\nextra\nb\nchanged\n"
        self.assertEqual(merge_content(base, local, target), b"a\r\nextra\r\nb\nchanged\r\n")

    def test_overlap_does_not_return_markers(self):
        with self.assertRaisesRegex(ValueError, "冲突") as caught:
            merge_content(b"a\n", b"ours\n", b"theirs\n")
        self.assertNotIn("<<<<<<<", str(caught.exception))

    def test_binary_content_is_opaque(self):
        for prefix in (b"\0", b"\xff"):
            base = prefix + b"a\n"
            target = prefix + b"a\r\n"
            with self.subTest(prefix=prefix):
                self.assertEqual(merge_content(base, base, target), target)
                self.assertEqual(merge_content(base, target, base), target)
                self.assertEqual(merge_content(b"a\n", b"a\r\n", target), target)
                with self.assertRaisesRegex(ValueError, "二进制|UTF-8"):
                    merge_content(base, prefix + b"local\n", target)

    def test_git_failure_cleans_up_temporary_files(self):
        for failure in (OSError("missing git"), subprocess.CompletedProcess([], 255, b"", b"error")):
            with self.subTest(failure=failure), patch("subprocess.run", side_effect=[failure]) as run:
                with self.assertRaisesRegex(ValueError, "git merge-file"):
                    merge_content(b"a", b"b", b"c")
                self.assertFalse(Path(run.call_args.kwargs["cwd"]).exists())
