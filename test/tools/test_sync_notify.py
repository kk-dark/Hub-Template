"""通过提醒命令核对下游变更和 GitHub 写入，Git 仓库全部位于临时目录。"""

import io
import json
import os
import runpy
import sys
from contextlib import redirect_stdout
from unittest.mock import patch

from test_sync_pr import Fixture, LOCK, REPO, SCRIPT, URL, git, write

NOTIFY = SCRIPT.with_name("sync_notify.py")
TEMPLATE = "kk-dark/Hub-Template"
PROJECT = f"repos/{REPO}"


def release(tag, *, prerelease=False, draft=False):
    return {"tag_name": tag, "prerelease": prerelease, "draft": draft}


class Notifications(Fixture):
    def setUp(self):
        super().setUp()
        git(self.source, "remote", "set-url", "origin", f"https://github.com/{TEMPLATE}.git")
        self.releases = [[release("v1.0.0"), release("v1.1.0")]]
        self.default_branch = "stable"
        self.after_lookup = None

    def rest_issue(self):
        # 同一条记录，REST 和 gh issue view 返回的字段不同。
        row = dict(self.issue, state=self.issue["state"].lower())
        row["html_url"] = row.pop("url")
        return row

    def api(self, args, data):
        if args == ["api", f"repos/{TEMPLATE}/releases?per_page=100", "--paginate", "--slurp"]:
            return self.releases
        if args == ["api", PROJECT]:
            return {"full_name": REPO, "default_branch": self.default_branch}
        if args == ["api", PROJECT + "/commits/stable"]:
            return {"sha": self.base}
        if args == ["api", PROJECT + "/issues?state=all&per_page=100", "--paginate", "--slurp"]:
            if self.after_lookup:
                self.after_lookup()
            if not self.issue:
                return [[]]
            row = self.rest_issue()
            # GitHub 将 PR 混在 Issue 中，真正的提醒在第二页。
            return [[dict(row, number=8, html_url=URL + "/pull/8", pull_request={})], [row]]
        if args == ["api", PROJECT + "/issues", "--method", "POST", "--input", "-"]:
            self.assertIsNone(self.issue, "重复建单")
            payload = json.loads(data)
            self.assertEqual(set(payload), {"title", "body"})
            self.writes.append("issue")
            self.issue = dict(payload, number=7, state="OPEN", url=URL + "/issues/7")
            if self.lose_response:
                raise OSError("创建响应中断")
            return self.rest_issue()
        if args == ["api", PROJECT + "/issues/7"]:
            return self.rest_issue()
        self.fail(f"意外调用 gh {args}")

    def run_tool(self, script, *args):
        argv = [str(script), *args, "--source", str(self.source), "--project", str(self.project)]
        output = io.StringIO()
        with (patch.object(sys, "argv", argv), patch.object(sys, "path", sys.path.copy()),
              patch.object(os, "environ", os.environ.copy()), patch("subprocess.run", self.transport),
              patch.object(self, "github", self.api), redirect_stdout(output)):
            runpy.run_path(str(script), run_name="__main__")
        return output.getvalue()

    def notify(self, *extra):
        return self.run_tool(NOTIFY, "--repo", REPO, *extra)

    def test_no_file_changes_ignore_newer_unreleased_tag(self):
        self.releases = [[release("v1.0.0")]]
        self.assertIn("无需更新", self.notify())
        self.assertEqual(self.writes, [])
        self.assertFalse((self.project / LOCK).exists())
        self.assertEqual(git(self.project, "status", "--porcelain"), "")

    def test_wrong_template_origin_stops_before_any_github_call(self):
        git(self.source, "remote", "set-url", "origin", "https://github.com/team/Hub-Template.git")
        with patch.object(self, "api", wraps=self.api) as api:
            with self.assertRaisesRegex(SystemExit, "模板 origin"):
                self.notify()
            api.assert_not_called()
        self.assertEqual(self.writes, [])

    def test_disabled_stack_only_release_does_not_open_an_issue(self):
        # 两个版本的公共文件相同，先用接入命令记录下游的实际基线。
        write(self.project, "AGENTS.md", "新入口\n")
        self.run_tool(SCRIPT.with_name("sync_template.py"), "adopt", "--version", "v1.1.0")
        git(self.project, "add", LOCK, "AGENTS.md")
        git(self.project, "commit", "-qm", "adopt v1.1.0")
        git(self.project, "push", "-q", str(self.remote), "stable")
        self.base = git(self.project, "rev-parse", "HEAD")
        path = "docs/stacks/python/README.md"
        write(self.source, path, "Python 项目规则\n")
        git(self.source, "add", path)
        git(self.source, "commit", "-qm", "python only")
        git(self.source, "tag", "v1.2.0")
        self.releases = [[release("v1.2.0")]]
        output = self.notify()
        self.assertIn("v1.2.0", output)
        self.assertIn("无需更新", output)
        self.assertEqual(self.writes, [])
        self.assertEqual(git(self.project, "status", "--porcelain"), "")

    def test_highest_stable_release_opens_one_issue_reused_by_prepare(self):
        for tag in ("v1.9.0", "v1.10.0"):
            git(self.source, "tag", tag)
        self.releases = [
            [release("v1.9.0"), release("v2.0.0", draft=True)],
            [release("v1.10.0"), release("v3.0.0", prerelease=True), release("v4.0.0-rc1")],
        ]
        self.assertIn(URL + "/issues/7", self.notify())
        self.assertEqual(self.writes, ["issue"])
        self.assertIn("v1.10.0", self.issue["title"])
        self.assertIn(self.base, self.issue["body"])
        self.assertIn(f"https://github.com/{TEMPLATE}/releases/tag/v1.10.0", self.issue["body"])
        self.assertEqual(git(self.project, "status", "--porcelain"), "")
        self.assertEqual(git(self.project, "branch", "--list"), "* stable")
        self.assertIn("关联 #7", self.sync("prepare", version="v1.10.0"))
        self.assertEqual(self.writes, ["issue"])

    def test_lost_response_reuses_the_open_issue_and_respects_closure(self):
        self.lose_response = True
        with self.assertRaisesRegex(SystemExit, "创建响应中断"):
            self.notify()
        self.lose_response = False
        self.assertIn(URL + "/issues/7", self.notify())
        self.issue["state"] = "CLOSED"
        self.assertIn("已关闭", self.notify())
        self.assertEqual(self.writes, ["issue"])

    def test_notification_survives_failed_ci_and_finishes_the_same_pr(self):
        self.notify()
        self.publish()
        self.assertIn("Fixes #7", self.pr["body"])
        self.ci = "FAILURE"
        self.finish(error="CI")
        self.assertEqual(self.writes, ["issue", "push", "pr"])
        self.assertEqual(git(self.remote, "rev-parse", "stable"), self.base)
        self.ci = "SUCCESS"
        self.assertIn("已核验", self.finish())
        self.assertEqual(self.writes, ["issue", "push", "pr", "review", "merge"])
        self.assertEqual(self.issue["state"], "CLOSED")
        self.assertEqual(git(self.remote, "show", "stable:AGENTS.md"), "新入口")

    def test_dry_run_leaves_applicable_update_untouched(self):
        output = self.notify("--dry-run")
        self.assertIn("预览", output)
        self.assertIn("AGENTS.md", output)
        self.assertEqual(self.writes, [])
        self.assertEqual(git(self.project, "status", "--porcelain"), "")

    def test_default_branch_advances_during_issue_lookup(self):
        def advance():
            self.base = git(self.remote, "commit-tree", "stable^{tree}", "-p", "stable", "-m", "advance")
            git(self.remote, "update-ref", "refs/heads/stable", self.base)

        self.after_lookup = advance
        with self.assertRaisesRegex(SystemExit, "默认分支"):
            self.notify()
        self.assertEqual(self.writes, [])

    def test_default_branch_changes_name_while_old_ref_remains(self):
        git(self.remote, "branch", "main", "stable")

        def change_default():
            self.default_branch = "main"

        self.after_lookup = change_default
        with self.assertRaisesRegex(SystemExit, "默认分支"):
            self.notify()
        self.assertEqual(self.writes, [])

    def test_conflicting_additions_do_not_open_an_issue(self):
        path = "docs/agent-local.md"
        for root, content in ((self.project, "项目补充\n"), (self.source, "模板补充\n")):
            write(root, path, content)
            git(root, "add", path)
            git(root, "commit", "-qm", "add instructions")
        git(self.project, "push", "-q", str(self.remote), "stable")
        self.base = git(self.project, "rev-parse", "HEAD")
        git(self.source, "tag", "v1.2.0")
        self.releases = [[release("v1.2.0")]]
        with self.assertRaisesRegex(SystemExit, "冲突"):
            self.notify()
        self.assertEqual(self.writes, [])
        self.assertEqual(git(self.project, "status", "--porcelain"), "")
