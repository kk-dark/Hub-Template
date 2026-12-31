"""在独立的本地 Git 仓库中核对模板和下游身份。"""

import contextlib
import io
import os
import runpy
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "tools/sync_identity.py"
verify_identity = runpy.run_path(SCRIPT)["verify_identity"]
REPO = "My-Team/Project_1.2"
URL = "https://github.com/My-Team/Project_1.2.git"


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, env=os.environ)


def repository(root, url):
    root.mkdir()
    git(root, "init", "-q")
    git(root, "remote", "add", "origin", url)
    return root


class SyncIdentity(unittest.TestCase):
    def setUp(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="")
        self.enterContext(patch.object(os, "environ", env))
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = repository(self.root / "模板", "git@github.com:kk-dark/Hub-Template.git")
        self.project = repository(self.root / "下游 项目", URL)

    def test_rejects_identical_or_nested_workspaces(self):
        inner = repository(self.source / "inner", URL)
        for source, project in ((self.source, self.source), (self.source, inner), (inner, self.source)):
            with self.subTest(source=source, project=project), self.assertRaisesRegex(ValueError, "嵌套"):
                verify_identity(source, project, REPO)

    def test_requires_independent_git_roots(self):
        subdir = self.project / "src"
        subdir.mkdir()
        linked = self.root / "linked"
        git(self.source, "worktree", "add", "--orphan", "-b", "linked", linked)
        for source, project, reason in (
            (self.source, subdir, "根目录"),
            (subdir, self.source, "根目录"),
            (self.source, linked, "git-common-dir"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                verify_identity(source, project, REPO)

    def test_requires_explicit_github_slug(self):
        for repo in ("", URL, "team", "team/", "/project", "team/foo/bar", "team/project.git",
                     "-team/project", "bad--name/project", "name-/project", "bad_name/project",
                     "team/.", "team/..", "team/a b", "team/K", "team/a?x", "team/%2e",
                     "a" * 40 + "/test", "team/" + "x" * 101):
            with self.subTest(repo=repo), self.assertRaisesRegex(ValueError, "OWNER/REPO"):
                verify_identity(self.source, self.project, repo)

    def test_blocks_original_template_even_when_source_is_a_mirror(self):
        git(self.source, "remote", "set-url", "origin", "git@github.com:mirror/template.git")
        git(self.project, "remote", "set-url", "origin", "https://github.com/kk-dark/Hub-Template")
        with self.assertRaisesRegex(ValueError, "模板"):
            verify_identity(self.source, self.project, "KK-DARK/hub-template")

    def test_matches_explicit_target_across_github_url_formats(self):
        git(self.project, "config", "remote.origin.pushurl", "ssh://git@GitHub.com/my-team/PROJECT_1.2")
        self.assertIsNone(verify_identity(self.source, self.project, REPO.lower()))
        with self.assertRaisesRegex(ValueError, "下游"):
            verify_identity(self.source, self.project, "another/project")

    def test_blocks_two_clones_of_the_same_repository(self):
        git(self.source, "remote", "set-url", "origin", "git@github.com:my-team/PROJECT_1.2")
        with self.assertRaisesRegex(ValueError, "模板"):
            verify_identity(self.source, self.project, REPO)

    def test_rejects_mirror_push_configuration(self):
        git(self.project, "config", "remote.origin.mirror", "true")
        with self.assertRaisesRegex(ValueError, "mirror"):
            verify_identity(self.source, self.project, REPO)

    def test_requires_verifiable_origin_on_both_sides(self):
        for root, role in ((self.project, "下游"), (self.source, "模板")):
            git(root, "remote", "remove", "origin")
            with self.subTest(role=role), self.assertRaisesRegex(ValueError, role + ".*origin"):
                verify_identity(self.source, self.project, REPO)
            git(root, "remote", "add", "origin", URL)

    def test_rejects_multiple_urls_including_duplicates(self):
        for key in ("pushurl", "url"):
            git(self.project, "config", "remote.origin." + key, URL)
            git(self.project, "config", "--add", "remote.origin." + key, URL)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "origin"):
                verify_identity(self.source, self.project, REPO)
            git(self.project, "config", "--unset-all", "remote.origin." + key)

    def test_rejects_different_push_destinations_on_either_side(self):
        for root in (self.project, self.source):
            git(root, "config", "remote.origin.pushurl", "git@github.com:other/repo")
            with self.subTest(root=root), self.assertRaisesRegex(ValueError, "push"):
                verify_identity(self.source, self.project, REPO)
            git(root, "config", "--unset", "remote.origin.pushurl")

    def test_checks_effective_urls_after_git_rewrites(self):
        for mode in ("pushInsteadOf", "insteadOf"):
            key = "url.https://github.com/kk-dark/Hub-Template.git." + mode
            git(self.project, "config", key, URL)
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "origin"):
                verify_identity(self.source, self.project, REPO)
            git(self.project, "config", "--unset", key)

    def test_rejects_unsupported_or_credentialed_urls_without_echoing_them(self):
        for url in (
            "../template", "file:///tmp/template", "http://github.com/team/template",
            "https://github.com.example/team/template", "https://github.com/team/template?token=secret",
            "https://user:secret@github.com/team/template", "git@github.com:team/template/extra",
            "ssh://secret@github.com/team/template", "GIT@github.com:team/template",
        ):
            git(self.source, "config", "remote.origin.url", url)
            output = io.StringIO()
            with self.subTest(url=url), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                with self.assertRaisesRegex(ValueError, "模板.*origin") as error:
                    verify_identity(self.source, self.project, REPO)
                self.assertEqual(output.getvalue(), "")
                self.assertNotIn(url, str(error.exception))
                self.assertNotIn("secret", str(error.exception))
